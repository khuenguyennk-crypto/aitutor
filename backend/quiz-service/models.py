from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, SmallInteger, String, Unicode, UnicodeText, func

from db import Base


class Quiz(Base):
    __tablename__ = "quizzes"

    quiz_id = Column(BigInteger, primary_key=True, autoincrement=True)
    course_id = Column(BigInteger, nullable=False)
    kind = Column(String(10), nullable=False)
    owner_id = Column(BigInteger, nullable=True)
    created_by_name = Column(Unicode(255))
    created_by_id = Column(BigInteger, nullable=True)
    title = Column(Unicode(255), nullable=False)
    scope = Column(Unicode(255))
    is_public = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.getdate())
    updated_at = Column(DateTime, server_default=func.getdate(), onupdate=func.getdate())


class QuizClass(Base):
    __tablename__ = "quiz_classes"

    quiz_id = Column(BigInteger, ForeignKey("quizzes.quiz_id", ondelete="CASCADE"), primary_key=True)
    class_id = Column(BigInteger, primary_key=True)
    created_at = Column(DateTime, server_default=func.getdate())


class Question(Base):
    __tablename__ = "questions"

    question_id = Column(BigInteger, primary_key=True, autoincrement=True)
    quiz_id = Column(BigInteger, ForeignKey("quizzes.quiz_id", ondelete="CASCADE"), nullable=False)
    order_index = Column(Integer, nullable=False)
    text = Column(UnicodeText, nullable=False)
    options = Column(UnicodeText, nullable=False)
    answer = Column(SmallInteger, nullable=False)
    explanation = Column(UnicodeText)
    image_path = Column(Unicode(500))
    source_chunk_id = Column(BigInteger)
    source_label = Column(Unicode(500))
    source_text = Column(UnicodeText)
    evidence_text = Column(UnicodeText)


class Attempt(Base):
    __tablename__ = "attempts"

    attempt_id = Column(BigInteger, primary_key=True, autoincrement=True)
    quiz_id = Column(BigInteger, ForeignKey("quizzes.quiz_id", ondelete="CASCADE"), nullable=False)
    student_id = Column(BigInteger, nullable=False)
    class_id = Column(BigInteger, nullable=True)
    status = Column(String(12), nullable=False, default="IN_PROGRESS")
    started_at = Column(DateTime, server_default=func.getdate())
    submitted_at = Column(DateTime)
    score = Column(Integer)
    total = Column(Integer, nullable=False, default=0)


class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"

    attempt_answer_id = Column(BigInteger, primary_key=True, autoincrement=True)
    attempt_id = Column(BigInteger, ForeignKey("attempts.attempt_id", ondelete="CASCADE"), nullable=False)
    question_id = Column(BigInteger, ForeignKey("questions.question_id"), nullable=False)
    chosen = Column(SmallInteger)
    is_correct = Column(Boolean)
    updated_at = Column(DateTime, server_default=func.getdate(), onupdate=func.getdate())
