from pydantic import BaseModel, Field


class DataSourceInfo(BaseModel):
    id: str
    name: str
    is_default: bool
    available: bool
    created_at: str | None = None
    household_count: int = 0


class DataSourceDetail(DataSourceInfo):
    created_by: str | None = None
    import_filename: str | None = None
    reading_count: int = 0


class DataSourceList(BaseModel):
    items: list[DataSourceInfo]


class DataSourceDetailList(BaseModel):
    items: list[DataSourceDetail]


class CreateDataSourceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
