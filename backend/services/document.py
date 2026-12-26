import asyncio
import hashlib
import uuid
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from config.settings import get_settings
from core.exceptions import BadRequestException, NotFoundException
from repositories.document import DocumentRepository
from repositories.world import WorldRepository
from schemas.document import DocumentCreate, DocumentResponse, DocumentStatsResponse
from services.extraction import ExtractionService


class DocumentService:
    """Service layer for Document entities."""

    def __init__(
        self,
        document_repository: DocumentRepository,
        world_repository: WorldRepository,
        document_chunk_repository=None,
    ):
        self.document_repository = document_repository
        self.world_repository = world_repository
        self.document_chunk_repository = document_chunk_repository
        self.settings = get_settings()

    async def create_document(self, data: DocumentCreate) -> DocumentResponse:
        """Create a new document. Validates that the world exists."""
        world = await self.world_repository.get(data.world_id)
        if not world:
            raise NotFoundException(detail="World not found.")

        document = await self.document_repository.create(**data.model_dump())
        return DocumentResponse.model_validate(document)

    async def upload_document(
        self, world_id: UUID, file: UploadFile
    ) -> DocumentResponse:
        """Process an uploaded document, store it locally, extract text, and save to DB."""
        world = await self.world_repository.get(world_id)
        if not world:
            raise NotFoundException(detail="World not found.")

        content_type = file.content_type or "application/octet-stream"
        if content_type not in ExtractionService.SUPPORTED_MIME_TYPES:
            raise BadRequestException(detail=f"Unsupported file type: {content_type}")

        doc_type = ExtractionService.SUPPORTED_MIME_TYPES[content_type]

        # Ensure upload directory exists
        upload_dir = Path(self.settings.upload_dir)
        upload_dir.mkdir(parents=True, exist_ok=True)

        # Generate unique storage filename
        unique_id = uuid.uuid4()
        extension = "." + doc_type
        storage_filename = f"{unique_id}{extension}"
        storage_path = upload_dir / storage_filename

        # Save file and calculate checksum & size
        sha256_hash = hashlib.sha256()
        file_size = 0

        try:
            with open(storage_path, "xb") as f_out:
                while chunk := await file.read(8192):
                    file_size += len(chunk)
                    if file_size > self.settings.max_upload_bytes:
                        raise BadRequestException(detail="Upload exceeds size limit.")
                    f_out.write(chunk)
                    sha256_hash.update(chunk)
            checksum = sha256_hash.hexdigest()
            extracted_text = await asyncio.to_thread(
                ExtractionService.extract_text, str(storage_path), content_type
            )
            if (
                not extracted_text
                or not extracted_text.strip()
                or "\x00" in extracted_text
                or len(extracted_text) > 2_000_000
            ):
                raise BadRequestException(
                    detail="Empty, unreadable or oversized document."
                )
        except Exception:
            storage_path.unlink(missing_ok=True)
            raise

        # Create database record
        doc_data = DocumentCreate(
            world_id=world_id,
            filename=file.filename or "unknown",
            document_type=doc_type,
            content_type=content_type,
            storage_path=str(storage_path),
            file_size=file_size,
            checksum=checksum,
            extracted_text=extracted_text,
        )

        document = await self.document_repository.create(**doc_data.model_dump())
        return DocumentResponse.model_validate(document)

    async def get_document(self, document_id: UUID) -> DocumentResponse:
        """Retrieve a document by its ID."""
        document = await self.document_repository.get(document_id)
        if not document:
            raise NotFoundException(detail="Document not found.")
        return DocumentResponse.model_validate(document)

    async def get_document_stats(self, document_id: UUID) -> DocumentStatsResponse:
        """Retrieve benchmark stats (chunk count, estimated page count) for a document."""
        document = await self.document_repository.get(document_id)
        if not document:
            raise NotFoundException(detail="Document not found.")

        chunk_count = 0
        if self.document_chunk_repository:
            chunks = await self.document_chunk_repository.get_by_document(document_id)
            chunk_count = len(chunks)

        text = document.extracted_text or ""
        page_count = max(1, len(text) // 3000) if text else 0

        return DocumentStatsResponse(chunk_count=chunk_count, page_count=page_count)

    async def get_all_documents(
        self, skip: int = 0, limit: int = 100
    ) -> Sequence[DocumentResponse]:
        """Retrieve all documents."""
        documents = await self.document_repository.get_all(skip=skip, limit=limit)
        return [DocumentResponse.model_validate(doc) for doc in documents]

    async def get_documents_by_world(
        self, world_id: UUID, skip: int = 0, limit: int = 100
    ) -> Sequence[DocumentResponse]:
        """Retrieve documents by world ID."""
        world = await self.world_repository.get(world_id)
        if not world:
            raise NotFoundException(detail="World not found.")

        documents = await self.document_repository.get_by_world_id(
            world_id, skip=skip, limit=limit
        )
        return [DocumentResponse.model_validate(doc) for doc in documents]

    async def delete_document(self, document_id: UUID) -> None:
        """Delete a document by its ID."""
        deleted = await self.document_repository.delete(document_id)
        if not deleted:
            raise NotFoundException(detail="Document not found.")
