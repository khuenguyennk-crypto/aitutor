from sqlalchemy import BigInteger, Column, Date, DateTime, ForeignKey, String, Unicode, func

from db import Base


class ExamPeriod(Base):
    __tablename__ = "exam_periods"

    period_id = Column(BigInteger, primary_key=True, autoincrement=True)
    exam_type = Column(String(10), nullable=False)
    semester = Column(Unicode(20), nullable=False)
    name = Column(Unicode(255))
    created_at = Column(DateTime, server_default=func.getdate())


class ExamSession(Base):
    __tablename__ = "exam_sessions"

    session_id = Column(BigInteger, primary_key=True, autoincrement=True)
    period_id = Column(BigInteger, ForeignKey("exam_periods.period_id", ondelete="CASCADE"), nullable=False)
    exam_date = Column(Date, nullable=False)
    created_at = Column(DateTime, server_default=func.getdate())


class ExamSessionClass(Base):
    __tablename__ = "exam_session_classes"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(BigInteger, ForeignKey("exam_sessions.session_id", ondelete="CASCADE"), nullable=False)
    class_id = Column(BigInteger, nullable=False)
    course_id = Column(BigInteger, nullable=False)
