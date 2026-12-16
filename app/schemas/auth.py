"""Регистрация, вход и смена пароля"""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.user import UserRole

# Имя и фамилия с заглавной, только кириллица
CYRILLIC_NAME = r"^[А-ЯЁ][а-яё]+$"
# Логин латиницей, с буквы, от 3 до 50 символов
LOGIN_PATTERN = r"^[A-Za-z][A-Za-z0-9]{2,49}$"
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterIn(BaseModel):
    first_name: str = Field(pattern=CYRILLIC_NAME)
    last_name: str = Field(pattern=CYRILLIC_NAME)
    login: str = Field(pattern=LOGIN_PATTERN)
    # Только длина. Цифры и спецсимвол не требуются
    password: str = Field(min_length=8, max_length=64)
    email: str | None = Field(
        default=None, max_length=255, pattern=EMAIL_PATTERN
    )


class LoginIn(BaseModel):
    # Логин и пароль здесь не сверяем с шаблоном: они уже лежат в базе
    login: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=64)


class PasswordIn(BaseModel):
    # Старый пароль только сверяем с хешем, поэтому нет правила длины
    old_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=8, max_length=64)

    @model_validator(mode="after")
    def passwords_differ(self) -> "PasswordIn":
        if self.old_password == self.new_password:
            raise ValueError("Новый пароль совпадает со старым")
        return self


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=1)


class RoleIn(BaseModel):
    role: UserRole


class UserOut(BaseModel):
    # Пароля и хеша в списке нет, в JSON они не попадут
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    login: str
    email: str | None
    role: UserRole


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
