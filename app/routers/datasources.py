from fastapi import APIRouter

from app.schemas.datasource import DataSourceInfo, DataSourceList
from app.services import datasources

router = APIRouter(prefix="/datasources", tags=["Data sources"])


@router.get("", response_model=DataSourceList)
def list_data_sources() -> DataSourceList:
    """List selectable data sources for the login screen.

    This endpoint is intentionally unauthenticated: the login form has to know
    which data sources exist before a token can be issued.
    """
    return DataSourceList(
        items=[
            DataSourceInfo(**item)
            for item in datasources.describe_all(with_counts=True)
        ]
    )
