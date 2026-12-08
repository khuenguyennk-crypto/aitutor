from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, String, Unicode, UnicodeText, func

from db import Base


class Course(Base):
    __tablename__ = "courses"

    course_id = Column(BigInteger, primary_key=True, autoincrement=True)
    code = Column(Unicode(20), nullable=False)
    name = Column(Unicode(255), nullable=False)
    description = Column(UnicodeText)
    status = Column(String(10), nullable=False, default="ACTIVE")
    created_at = Column(DateTime, server_default=func.getdate())
    updated_at = Column(DateTime, server_default=func.getdate())


class ClassRoom(Base):
    __tablename__ = "classes"

    class_id = Column(BigInteger, primary_key=True, autoincrement=True)
    course_id = Column(BigInteger, ForeignKey("courses.course_id", ondelete="CASCADE"), nullable=False)
    code = Column(Unicode(30), nullable=False)
    name = Column(Unicode(255))
    semester = Column(Unicode(20))
    teacher_id = Column(BigInteger, nullable=False)
    status = Column(String(10), nullable=False, default="ACTIVE")
    ended_at = Column(DateTime, nullable=True)
    empty_since = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.getdate())


class ClassMember(Base):
    __tablename__ = "class_members"

    member_id = Column(BigInteger, primary_key=True, autoincrement=True)
    class_id = Column(BigInteger, ForeignKey("classes.class_id", ondelete="CASCADE"), nullable=False)
    student_id = Column(BigInteger, nullable=False)
    created_at = Column(DateTime, server_default=func.getdate())


class MemberRequest(Base):
    __tablename__ = "member_requests"

    request_id = Column(BigInteger, primary_key=True, autoincrement=True)
    class_id = Column(BigInteger, ForeignKey("classes.class_id", ondelete="CASCADE"), nullable=False)
    requested_by_name = Column(Unicode(255))
    created_at = Column(DateTime, server_default=func.getdate())


class MemberRequestItem(Base):
    __tablename__ = "member_request_items"

    item_id = Column(BigInteger, primary_key=True, autoincrement=True)
    request_id = Column(BigInteger, ForeignKey("member_requests.request_id", ondelete="CASCADE"), nullable=False)
    student_id = Column(BigInteger, nullable=False)
    status = Column(String(10), nullable=False, default="PENDING")
    reject_reason = Column(Unicode(255), nullable=True)
    decided_at = Column(DateTime, nullable=True)
