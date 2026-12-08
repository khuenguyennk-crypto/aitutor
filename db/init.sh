#!/bin/bash
set -e

/opt/mssql-tools18/bin/sqlcmd -S sqlserver -U sa -P "$SA_PASSWORD" -C -I -b -i /db/init.sql \
  -v AUTH_DB_PASSWORD="$AUTH_DB_PASSWORD" \
     COURSE_DB_PASSWORD="$COURSE_DB_PASSWORD" \
     DOCUMENT_DB_PASSWORD="$DOCUMENT_DB_PASSWORD" \
     CHAT_DB_PASSWORD="$CHAT_DB_PASSWORD" \
     QUIZ_DB_PASSWORD="$QUIZ_DB_PASSWORD" \
     EXAM_DB_PASSWORD="$EXAM_DB_PASSWORD"

echo "Khởi tạo database xong."
