from app.domain.entities import ItemEntity
from app.repositories.ports import UnitOfWork
from app.schemas.item import ItemCreate
from app.services.item_service import create_item
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string


def create_random_item(uow: UnitOfWork) -> ItemEntity:
    user = create_random_user(uow)
    title = random_lower_string()
    description = random_lower_string()
    item_in = ItemCreate(title=title, description=description)
    return create_item(uow, user, item_in)
