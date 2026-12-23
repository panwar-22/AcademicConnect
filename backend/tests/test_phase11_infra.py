import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_db_pool_settings_validation() -> None:
    s = Settings(db_pool_size=8, db_max_overflow=4, db_pool_recycle_seconds=900)
    assert s.db_pool_size == 8
    assert s.db_max_overflow == 4

    with pytest.raises(ValidationError):
        Settings(db_pool_size=0)
    with pytest.raises(ValidationError):
        Settings(db_max_overflow=-1)
    with pytest.raises(ValidationError):
        Settings(db_pool_recycle_seconds=10)
