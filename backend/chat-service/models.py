from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, String, Unicode, UnicodeText, func

from db import Base


class Conversation(Base):
    __tablename__ = "conversations"

    conversation_id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, nullable=False)
    course_id = Column(BigInteger, nullable=False)
    title = Column(Unicode(255), nullable=False, default="Cuộc trò chuyện mới")
    created_at = Column(DateTime, server_default=func.getdate())
    updated_at = Column(DateTime, server_default=func.getdate())


class Message(Base):
    __tablename__ = "messages"

    message_id = Column(BigInteger, primary_key=True, autoincrement=True)
    conversation_id = Column(BigInteger, ForeignKey("conversations.conversation_id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)
    content = Column(UnicodeText, nullable=False)
    sources = Column(UnicodeText)
    verification = Column(UnicodeText)
    quiz_id = Column(BigInteger)
    created_at = Column(DateTime, server_default=func.getdate())
