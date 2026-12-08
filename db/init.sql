IF DB_ID('auth_db') IS NULL CREATE DATABASE auth_db;
IF DB_ID('course_db') IS NULL CREATE DATABASE course_db;
IF DB_ID('document_db') IS NULL CREATE DATABASE document_db;
IF DB_ID('chat_db') IS NULL CREATE DATABASE chat_db;
IF DB_ID('quiz_db') IS NULL CREATE DATABASE quiz_db;
IF DB_ID('exam_db') IS NULL CREATE DATABASE exam_db;
GO

IF SUSER_ID('auth_user') IS NULL CREATE LOGIN auth_user WITH PASSWORD = '$(AUTH_DB_PASSWORD)', CHECK_POLICY = OFF;
IF SUSER_ID('course_user') IS NULL CREATE LOGIN course_user WITH PASSWORD = '$(COURSE_DB_PASSWORD)', CHECK_POLICY = OFF;
IF SUSER_ID('document_user') IS NULL CREATE LOGIN document_user WITH PASSWORD = '$(DOCUMENT_DB_PASSWORD)', CHECK_POLICY = OFF;
IF SUSER_ID('chat_user') IS NULL CREATE LOGIN chat_user WITH PASSWORD = '$(CHAT_DB_PASSWORD)', CHECK_POLICY = OFF;
IF SUSER_ID('quiz_user') IS NULL CREATE LOGIN quiz_user WITH PASSWORD = '$(QUIZ_DB_PASSWORD)', CHECK_POLICY = OFF;
IF SUSER_ID('exam_user') IS NULL CREATE LOGIN exam_user WITH PASSWORD = '$(EXAM_DB_PASSWORD)', CHECK_POLICY = OFF;
GO

USE auth_db;
IF USER_ID('auth_user') IS NULL BEGIN CREATE USER auth_user FOR LOGIN auth_user; ALTER ROLE db_owner ADD MEMBER auth_user; END;

IF OBJECT_ID('users') IS NULL
CREATE TABLE users (
    user_id      BIGINT IDENTITY(1,1) PRIMARY KEY,
    google_id    NVARCHAR(255) NULL,
    email        NVARCHAR(254) NOT NULL,
    full_name    NVARCHAR(255) NULL,
    student_code NVARCHAR(20)  NULL,
    phone        NVARCHAR(20)  NULL,
    avatar_url   NVARCHAR(500) NULL,
    role         NVARCHAR(20)  NOT NULL DEFAULT 'STUDENT',
    is_active    BIT NOT NULL DEFAULT 1,
    status       NVARCHAR(10)  NOT NULL DEFAULT 'ACTIVE',
    created_at   DATETIME2 NOT NULL DEFAULT GETDATE(),
    updated_at   DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_status CHECK (status IN ('ACTIVE','DELETING')),
    CONSTRAINT ck_users_role CHECK (role IN ('STUDENT','TEACHER','ADMIN')),
    CONSTRAINT ck_users_code CHECK ((role = 'STUDENT' AND student_code IS NOT NULL) OR (role <> 'STUDENT' AND student_code IS NULL))
);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ux_users_google_id')
    CREATE UNIQUE INDEX ux_users_google_id ON users(google_id) WHERE google_id IS NOT NULL;
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'ux_users_student_code')
    CREATE UNIQUE INDEX ux_users_student_code ON users(student_code) WHERE student_code IS NOT NULL;
IF COL_LENGTH('users', 'status') IS NULL
    ALTER TABLE users ADD status NVARCHAR(10) NOT NULL
        CONSTRAINT df_users_status DEFAULT 'ACTIVE'
        CONSTRAINT ck_users_status CHECK (status IN ('ACTIVE','DELETING'));
GO

USE course_db;
IF USER_ID('course_user') IS NULL BEGIN CREATE USER course_user FOR LOGIN course_user; ALTER ROLE db_owner ADD MEMBER course_user; END;

IF OBJECT_ID('courses') IS NULL
CREATE TABLE courses (
    course_id   BIGINT IDENTITY(1,1) PRIMARY KEY,
    code        NVARCHAR(20)  NOT NULL,
    name        NVARCHAR(255) NOT NULL,
    description NVARCHAR(MAX) NULL,
    status      NVARCHAR(10)  NOT NULL DEFAULT 'ACTIVE',
    created_at  DATETIME2 NOT NULL DEFAULT GETDATE(),
    updated_at  DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT uq_courses_code UNIQUE (code),
    CONSTRAINT ck_courses_status CHECK (status IN ('ACTIVE','DELETING'))
);
IF COL_LENGTH('courses', 'status') IS NULL
    ALTER TABLE courses ADD status NVARCHAR(10) NOT NULL
        CONSTRAINT df_courses_status DEFAULT 'ACTIVE'
        CONSTRAINT ck_courses_status CHECK (status IN ('ACTIVE','DELETING'));
IF COL_LENGTH('courses', 'updated_at') IS NULL
    ALTER TABLE courses ADD updated_at DATETIME2 NOT NULL
        CONSTRAINT df_courses_updated_at DEFAULT GETDATE();

IF OBJECT_ID('classes') IS NULL
CREATE TABLE classes (
    class_id    BIGINT IDENTITY(1,1) PRIMARY KEY,
    course_id   BIGINT NOT NULL REFERENCES courses(course_id) ON DELETE CASCADE,
    code        NVARCHAR(30)  NOT NULL,
    name        NVARCHAR(255) NULL,
    semester    NVARCHAR(20)  NULL,
    teacher_id  BIGINT NOT NULL,
    status      NVARCHAR(10)  NOT NULL DEFAULT 'ACTIVE',
    ended_at    DATETIME2 NULL,
    empty_since DATETIME2 NULL,
    created_at  DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT uq_classes_code UNIQUE (code),
    CONSTRAINT ck_classes_status CHECK (status IN ('ACTIVE','ENDED')),
    CONSTRAINT ck_classes_ended CHECK ((status = 'ACTIVE' AND ended_at IS NULL) OR (status = 'ENDED' AND ended_at IS NOT NULL)),
    CONSTRAINT ck_classes_empty CHECK (empty_since IS NULL OR status = 'ENDED')
);

IF OBJECT_ID('class_members') IS NULL
CREATE TABLE class_members (
    member_id  BIGINT IDENTITY(1,1) PRIMARY KEY,
    class_id   BIGINT NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    student_id BIGINT NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT uq_members UNIQUE (class_id, student_id)
);

IF OBJECT_ID('member_requests') IS NULL
CREATE TABLE member_requests (
    request_id        BIGINT IDENTITY(1,1) PRIMARY KEY,
    class_id          BIGINT NOT NULL REFERENCES classes(class_id) ON DELETE CASCADE,
    requested_by_name NVARCHAR(255) NULL,
    created_at        DATETIME2 NOT NULL DEFAULT GETDATE()
);

IF OBJECT_ID('member_request_items') IS NULL
CREATE TABLE member_request_items (
    item_id       BIGINT IDENTITY(1,1) PRIMARY KEY,
    request_id    BIGINT NOT NULL REFERENCES member_requests(request_id) ON DELETE CASCADE,
    student_id    BIGINT NOT NULL,
    status        NVARCHAR(10) NOT NULL DEFAULT 'PENDING',
    reject_reason NVARCHAR(255) NULL,
    decided_at    DATETIME2 NULL,
    CONSTRAINT uq_request_items UNIQUE (request_id, student_id),
    CONSTRAINT ck_items_status CHECK (status IN ('PENDING','APPROVED','REJECTED')),
    CONSTRAINT ck_items_reason CHECK (status <> 'REJECTED' OR reject_reason IS NOT NULL)
);
GO

USE document_db;
IF USER_ID('document_user') IS NULL BEGIN CREATE USER document_user FOR LOGIN document_user; ALTER ROLE db_owner ADD MEMBER document_user; END;

IF OBJECT_ID('documents') IS NULL
CREATE TABLE documents (
    document_id         BIGINT IDENTITY(1,1) PRIMARY KEY,
    course_id           BIGINT NOT NULL,
    scope               NVARCHAR(10)  NOT NULL,
    uploaded_by_name    NVARCHAR(255) NULL,
    created_by_id       BIGINT NULL,
    is_public           BIT NOT NULL DEFAULT 0,
    title               NVARCHAR(255) NOT NULL,
    file_path           NVARCHAR(500) NOT NULL,
    original_name       NVARCHAR(255) NULL,
    file_type           NVARCHAR(10)  NULL,
    file_size           BIGINT NULL,
    status              NVARCHAR(20) NOT NULL DEFAULT 'PROCESSING',
    progress            SMALLINT NOT NULL DEFAULT 0,
    error_message       NVARCHAR(MAX) NULL,
    chunk_count         INT NOT NULL DEFAULT 0,
    progress_updated_at DATETIME2 NULL,
    uploaded_at         DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT ck_docs_scope CHECK (scope IN ('CORE','CLASS')),
    CONSTRAINT ck_docs_status CHECK (status IN ('PROCESSING','COMPLETED','FAILED')),
    CONSTRAINT ck_docs_progress CHECK (progress BETWEEN 0 AND 100),
    CONSTRAINT ck_docs_size CHECK (file_size <= 20971520)
);

IF OBJECT_ID('document_classes') IS NULL
CREATE TABLE document_classes (
    document_id BIGINT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    class_id    BIGINT NOT NULL,
    created_at  DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT pk_document_classes PRIMARY KEY (document_id, class_id)
);

IF OBJECT_ID('chunks') IS NULL
CREATE TABLE chunks (
    chunk_id     BIGINT IDENTITY(1,1) PRIMARY KEY,
    document_id  BIGINT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    page         INT NOT NULL,
    page_end     INT NOT NULL,
    page_label   NVARCHAR(10) NULL,
    text         NVARCHAR(MAX) NOT NULL,
    vector_index INT NOT NULL,
    CONSTRAINT uq_chunks_vector UNIQUE (document_id, vector_index),
    CONSTRAINT ck_chunks_page CHECK (page >= 1 AND page_end >= page)
);
GO

USE chat_db;
IF USER_ID('chat_user') IS NULL BEGIN CREATE USER chat_user FOR LOGIN chat_user; ALTER ROLE db_owner ADD MEMBER chat_user; END;

IF OBJECT_ID('conversations') IS NULL
CREATE TABLE conversations (
    conversation_id BIGINT IDENTITY(1,1) PRIMARY KEY,
    user_id         BIGINT NOT NULL,
    course_id       BIGINT NOT NULL,
    title           NVARCHAR(255) NOT NULL DEFAULT N'Cuộc trò chuyện mới',
    created_at      DATETIME2 NOT NULL DEFAULT GETDATE(),
    updated_at      DATETIME2 NOT NULL DEFAULT GETDATE()
);

IF OBJECT_ID('messages') IS NULL
CREATE TABLE messages (
    message_id      BIGINT IDENTITY(1,1) PRIMARY KEY,
    conversation_id BIGINT NOT NULL REFERENCES conversations(conversation_id) ON DELETE CASCADE,
    role            NVARCHAR(20)  NOT NULL,
    content         NVARCHAR(MAX) NOT NULL,
    sources         NVARCHAR(MAX) NULL,
    verification    NVARCHAR(MAX) NULL,
    quiz_id         BIGINT NULL,
    created_at      DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT ck_messages_role CHECK (role IN ('user','assistant')),
    CONSTRAINT ck_messages_extra CHECK (role = 'assistant' OR (sources IS NULL AND verification IS NULL AND quiz_id IS NULL))
);
GO

USE quiz_db;
IF USER_ID('quiz_user') IS NULL BEGIN CREATE USER quiz_user FOR LOGIN quiz_user; ALTER ROLE db_owner ADD MEMBER quiz_user; END;

IF OBJECT_ID('quizzes') IS NULL
CREATE TABLE quizzes (
    quiz_id         BIGINT IDENTITY(1,1) PRIMARY KEY,
    course_id       BIGINT NOT NULL,
    kind            NVARCHAR(10)  NOT NULL,
    owner_id        BIGINT NULL,
    created_by_name NVARCHAR(255) NULL,
    created_by_id   BIGINT NULL,
    title           NVARCHAR(255) NOT NULL,
    scope           NVARCHAR(255) NULL,
    is_public       BIT NOT NULL DEFAULT 0,
    created_at      DATETIME2 NOT NULL DEFAULT GETDATE(),
    updated_at      DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT ck_quizzes_kind CHECK (kind IN ('TEACHER','PRACTICE')),
    CONSTRAINT ck_quizzes_owner CHECK ((kind = 'TEACHER' AND owner_id IS NULL)
        OR (kind = 'PRACTICE' AND owner_id IS NOT NULL AND created_by_id IS NULL AND is_public = 0))
);

IF OBJECT_ID('quiz_classes') IS NULL
CREATE TABLE quiz_classes (
    quiz_id    BIGINT NOT NULL REFERENCES quizzes(quiz_id) ON DELETE CASCADE,
    class_id   BIGINT NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT pk_quiz_classes PRIMARY KEY (quiz_id, class_id)
);

IF OBJECT_ID('questions') IS NULL
CREATE TABLE questions (
    question_id     BIGINT IDENTITY(1,1) PRIMARY KEY,
    quiz_id         BIGINT NOT NULL REFERENCES quizzes(quiz_id) ON DELETE CASCADE,
    order_index     INT NOT NULL,
    text            NVARCHAR(MAX) NOT NULL,
    options         NVARCHAR(MAX) NOT NULL,
    answer          SMALLINT NOT NULL,
    explanation     NVARCHAR(MAX) NULL,
    image_path      NVARCHAR(500) NULL,
    source_chunk_id BIGINT NULL,
    source_label    NVARCHAR(500) NULL,
    source_text     NVARCHAR(MAX) NULL,
    evidence_text   NVARCHAR(MAX) NULL,
    CONSTRAINT uq_questions_order UNIQUE (quiz_id, order_index),
    CONSTRAINT ck_questions_answer CHECK (answer >= 0)
);

IF OBJECT_ID('attempts') IS NULL
CREATE TABLE attempts (
    attempt_id   BIGINT IDENTITY(1,1) PRIMARY KEY,
    quiz_id      BIGINT NOT NULL REFERENCES quizzes(quiz_id) ON DELETE CASCADE,
    student_id   BIGINT NOT NULL,
    class_id     BIGINT NULL,
    status       NVARCHAR(12) NOT NULL DEFAULT 'IN_PROGRESS',
    started_at   DATETIME2 NOT NULL DEFAULT GETDATE(),
    submitted_at DATETIME2 NULL,
    score        INT NULL,
    total        INT NOT NULL DEFAULT 0,
    CONSTRAINT ck_attempts_status CHECK (status IN ('IN_PROGRESS','SUBMITTED'))
);

IF OBJECT_ID('attempt_answers') IS NULL
CREATE TABLE attempt_answers (
    attempt_answer_id BIGINT IDENTITY(1,1) PRIMARY KEY,
    attempt_id        BIGINT NOT NULL REFERENCES attempts(attempt_id) ON DELETE CASCADE,
    question_id       BIGINT NOT NULL REFERENCES questions(question_id),
    chosen            SMALLINT NULL,
    is_correct        BIT NULL,
    updated_at        DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT uq_attempt_answers UNIQUE (attempt_id, question_id)
);
GO

USE exam_db;
IF USER_ID('exam_user') IS NULL BEGIN CREATE USER exam_user FOR LOGIN exam_user; ALTER ROLE db_owner ADD MEMBER exam_user; END;

IF OBJECT_ID('exam_periods') IS NULL
CREATE TABLE exam_periods (
    period_id  BIGINT IDENTITY(1,1) PRIMARY KEY,
    exam_type  NVARCHAR(10)  NOT NULL,
    semester   NVARCHAR(20)  NOT NULL,
    name       NVARCHAR(255) NULL,
    created_at DATETIME2 NOT NULL DEFAULT GETDATE(),
    CONSTRAINT uq_periods UNIQUE (exam_type, semester),
    CONSTRAINT ck_periods_type CHECK (exam_type IN ('MIDTERM','FINAL'))
);

IF OBJECT_ID('exam_sessions') IS NULL
CREATE TABLE exam_sessions (
    session_id BIGINT IDENTITY(1,1) PRIMARY KEY,
    period_id  BIGINT NOT NULL REFERENCES exam_periods(period_id) ON DELETE CASCADE,
    exam_date  DATE NOT NULL,
    created_at DATETIME2 NOT NULL DEFAULT GETDATE()
);

IF OBJECT_ID('exam_session_classes') IS NULL
CREATE TABLE exam_session_classes (
    id         BIGINT IDENTITY(1,1) PRIMARY KEY,
    session_id BIGINT NOT NULL REFERENCES exam_sessions(session_id) ON DELETE CASCADE,
    class_id   BIGINT NOT NULL,
    course_id  BIGINT NOT NULL,
    CONSTRAINT uq_session_classes UNIQUE (session_id, class_id)
);
GO
