"""Explicit offline recovery for interrupted runs. Stop API processes first."""

import asyncio
from datetime import UTC, datetime

from sqlalchemy import and_, or_, update

from core.database import AsyncSessionFactory
from models.evaluation_run import EvaluationRun


async def recover(session):
    stmt = (
        update(EvaluationRun)
        .where(
            or_(
                EvaluationRun.status == "running",
                and_(
                    EvaluationRun.status == "pending",
                    EvaluationRun.experiment_id.is_not(None),
                ),
            )
        )
        .values(
            status="failed",
            error_message="Interrupted execution",
            completed_at=datetime.now(UTC),
        )
    )
    result = await session.execute(stmt)
    await session.commit()
    return result.rowcount


async def main():
    async with AsyncSessionFactory() as session:
        print(await recover(session), "interrupted runs marked failed")


if __name__ == "__main__":
    asyncio.run(main())
