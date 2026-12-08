from typing import List, Optional

from pydantic import BaseModel


class CourseIn(BaseModel):
    code: str
    name: str
    description: Optional[str] = None


class CourseUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None


class ClassIn(BaseModel):
    course: int
    code: str
    name: Optional[str] = None
    semester: Optional[str] = None
    teacher: int


class ClassUpdate(BaseModel):
    code: Optional[str] = None
    name: Optional[str] = None
    semester: Optional[str] = None


class TransferIn(BaseModel):
    teacher: int


class CodesIn(BaseModel):
    student_codes: List[str]


class AddMembersIn(BaseModel):
    student_codes: List[str]
    move: bool = False


class MoveIn(BaseModel):
    target_class: int


class ApproveIn(BaseModel):
    item_ids: List[int]
    move: bool = False


class RejectIn(BaseModel):
    item_ids: List[int]
    reason: str


class ClassIdsIn(BaseModel):
    class_ids: List[int]
