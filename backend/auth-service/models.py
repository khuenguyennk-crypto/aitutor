from sqlalchemy import BigInteger, Boolean, Column, DateTime, String, Unicode, func

from db import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(BigInteger, primary_key=True, autoincrement=True)
    google_id = Column(String(255), nullable=True)
    email = Column(Unicode(254), nullable=False)
    full_name = Column(Unicode(255))
    student_code = Column(Unicode(20), nullable=True)
    phone = Column(Unicode(20), nullable=True)
    avatar_url = Column(Unicode(500), nullable=True)
    role = Column(String(20), nullable=False, default="STUDENT")
    is_active = Column(Boolean, nullable=False, default=True)
    status = Column(String(10), nullable=False, default="ACTIVE")
    created_at = Column(DateTime, server_default=func.getdate())
    updated_at = Column(DateTime, server_default=func.getdate(), onupdate=func.getdate())
