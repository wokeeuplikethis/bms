from pydantic import BaseModel, EmailStr, Field

class SetupRequest(BaseModel):
    setup_token: str = Field(min_length=16)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class UserResponse(BaseModel):
    id: str
    email: EmailStr
    role: str
    is_impersonating: bool = False
    admin_email: EmailStr | None = None
    impersonated_business_id: str | None = None

class AuthResponse(BaseModel):
    user: UserResponse
    csrf_token: str
