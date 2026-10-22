from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """SQLAlchemy 2 声明式基类。

    所有 ORM 模型的元数据（Base.metadata）由 Alembic autogenerate 使用，
    新增模型必须继承本类并在 `app.models.__init__` 中导出。
    """
