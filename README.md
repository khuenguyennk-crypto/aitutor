# AI Tutor

Đồ án cuối kỳ môn Kiến trúc hướng dịch vụ: trợ lý học tập theo môn học, kiến trúc microservice.

Admin tạo môn, upload giáo trình, mở lớp (chọn GV, thêm SV), thêm lịch thi → GV upload tài liệu ôn tập cho lớp mình, đề xuất thêm SV (chờ Admin duyệt) → SV hỏi đáp với chatbot theo môn → GV mở quiz cho lớp / SV tự tạo quiz ôn tập → SV làm bài, GV xem kết quả lớp → SV, GV tra lịch thi.

Kỹ thuật: ReactJS + Bootstrap + FastAPI + SQL Server + FAISS + OpenAI + Google OAuth + Docker. Không dùng LangChain.

## Các container

| Container | Thực hiện | DB | Port |
|---|---|---|---|
| frontend | React build trong Nginx; Nginx chuyển `/api` sang api-gateway | | 5173 |
| api-gateway | Cổng duy nhất frontend gọi tới: kiểm tra JWT, gắn `X-User-*`, chặn `/internal/*` | | 8000 |
| auth-service | Đăng nhập Google, cấp JWT, quản lý người dùng, điều phối xoá tài khoản | auth_db | 8001 |
| course-service | Môn, lớp học phần, SV của lớp, yêu cầu thêm SV, kiểm tra quyền theo môn / lớp | course_db | 8002 |
| document-service | Giáo trình + tài liệu lớp, tự đọc tài liệu, embedding, FAISS, tìm kiếm hybrid | document_db | 8003 |
| chat-service | Hội thoại, xử lý tin nhắn, kiểm chứng câu trả lời, SSE | chat_db | 8004 |
| quiz-service | Quiz GV, quiz tự ôn, sinh quiz + kiểm tra nguồn, làm bài, chấm điểm, thống kê | quiz_db | 8005 |
| exam-service | Kỳ thi, đợt thi theo lớp, lịch theo người xem | exam_db | 8006 |
| sqlserver | SQL Server 2022, 6 database riêng | | 1434 |
| db-init | Chạy 1 lần: tạo database, bảng, tài khoản DB cho từng service | | |

Các service gọi nhau qua API `/internal/...`, có header `X-Internal-Key`. Mỗi service chỉ đọc / ghi database của mình.

## Cấu trúc thư mục

```
aitutor/
├── docker-compose.yml
├── .env.example
├── db/                  init.sql (database, bảng), init.sh (chạy sqlcmd)
├── gateway/             api-gateway
├── backend/
│   ├── auth-service/
│   ├── course-service/
│   ├── document-service/
│   ├── chat-service/
│   ├── quiz-service/
│   └── exam-service/
└── frontend/
```

Mỗi service FastAPI có: `main.py` (khởi tạo app), `db.py` (kết nối SQL Server), `models.py` (bảng), `security.py` (đọc người dùng từ header gateway gắn), `http_client.py` + `clients.py` (gọi service khác), `routers/` (API công khai và nội bộ).

## Cần cài

- Docker Desktop (máy Mac chip M: bật "Use Rosetta for x86/amd64 emulation" vì image SQL Server chỉ có bản amd64).
- Tài khoản Google Cloud để tạo OAuth Client ID.
- OpenAI API key.

## Chạy project

1. Tạo Google OAuth Client ID: Google Cloud Console → APIs & Services → Credentials → Create credentials → OAuth client ID → loại **Web application**. Ở **Authorized JavaScript origins** thêm `http://localhost:5173`.
2. Copy `.env.example` thành `.env` rồi điền:
   - `SA_PASSWORD` và 6 mật khẩu `*_DB_PASSWORD`: ít nhất 8 ký tự, có chữ hoa, chữ thường, số, ký tự đặc biệt; không dùng dấu nháy `'`.
   - `JWT_SECRET`, `INTERNAL_KEY`: chuỗi dài ngẫu nhiên.
   - `GOOGLE_CLIENT_ID`: Client ID vừa tạo.
   - `ADMIN_EMAIL`: email Google của Admin đầu tiên (hệ thống không cho tự đăng ký, nên phải có sẵn 1 Admin).
   - `OPENAI_API_KEY`.
3. Chạy:

```bash
docker compose up --build
```

Lần đầu SQL Server khởi động hơi lâu (khoảng 30–60 giây); container `db-init` chạy xong thì các service mới bật.

4. Mở http://localhost:5173, đăng nhập Google bằng `ADMIN_EMAIL`. Sau đó Admin thêm môn, GV, SV (tay hoặc Import Excel trên từng bảng), mở lớp, upload giáo trình.

Kiểm tra các service: http://localhost:8000/api/health.

## Chạy frontend khi đang sửa code

```bash
cd frontend
npm install
VITE_GOOGLE_CLIENT_ID=<client id> npm run dev
```

Vite chuyển `/api` sang `http://localhost:8000` (api-gateway trong Docker).

## Một số điểm khác với file thiết kế

- `attempt_answers.question_id`: SQL Server không cho 2 đường xoá dây chuyền cùng tới một bảng, nên khoá ngoại này để NO ACTION; code xoá câu trả lời trước khi xoá câu hỏi / lượt làm.
- Thêm 2 API nội bộ nhỏ: `GET /internal/courses?ids=` (course-service, chat lấy mã / tên môn để hiện nhãn) và `POST /internal/search-scope` (document-service, quiz tìm hybrid khi không tìm được phạm vi bằng code).
- `GET /internal/access` nhận thêm `role` (course-service không lưu vai trò người dùng).

## Xoá môn và xoá tài khoản theo Saga

Xoá môn (course-service điều phối) và xoá tài khoản (auth-service điều phối) chạy theo Saga:

1. Chuyển trạng thái sang `DELETING` (chỉ chuyển được khi đang `ACTIVE`). Từ lúc này môn / tài khoản bị chặn: không thêm lớp, tài liệu, chat, quiz, lịch thi vào môn; không đăng nhập, không thêm vào lớp với tài khoản.
2. Gọi `/internal/...` của từng service để dọn dữ liệu. Các API này xoá theo `course_id` / `user_id` nên gọi lại nhiều lần vẫn an toàn.
3. Dọn xong mới xoá dòng trong database của mình. API trả `204`.

Nếu có service không phản hồi, môn / tài khoản giữ `DELETING`, API trả `202` và giao diện hiện "Đang xoá…". Việc nền chạy mỗi 15 giây tìm các dòng kẹt `DELETING` quá 60 giây để chạy lại bước 2–3. Xoá không hoàn tác được nên Saga chỉ đi tiếp và thử lại, không có bước bù trừ.

Duyệt / từ chối yêu cầu thêm SV đổi trạng thái có điều kiện (`PENDING` → `APPROVED` / `REJECTED`), nên khi 2 Admin xử lý cùng một yêu cầu thì người sau nhận lỗi `409 ALREADY_DECIDED`.
