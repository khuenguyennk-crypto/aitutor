from typing import List, Optional

from pydantic import BaseModel


class GoogleLoginRequest(BaseModel):
    id_token: str


class RefreshRequest(BaseModel):
    refresh: str


class UserOut(BaseModel):
    user_id: int
    email: str
    full_name: Optional[str] = None
    student_code: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    role: str
    is_active: bool
    status: str = "ACTIVE"

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    email: str
    full_name: str
    role: str
    student_code: Optional[str] = None
    phone: Optional[str] = None


class UserUpdate(BaseModel):
    email: Optional[str] = None
    full_name: Optional[str] = None
    student_code: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None


class CodesRequest(BaseModel):
    student_codes: List[str]


class EmailsRequest(BaseModel):
    emails: List[str]
