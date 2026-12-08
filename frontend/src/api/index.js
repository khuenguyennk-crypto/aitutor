import {request, streamPost} from './http.js';

function qs(params = {}) {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') sp.set(k, v);
  });
  const s = sp.toString();
  return s ? `?${s}` : '';
}

export const authApi = {
  google: (idToken) => request('/api/auth/google/', {method: 'POST', body: {id_token: idToken}}),
  me: () => request('/api/auth/me/'),
};

export const usersApi = {
  list: (role, search) => request(`/api/users/${qs({role, search})}`),
  create: (body) => request('/api/users/', {method: 'POST', body}),
  update: (id, body) => request(`/api/users/${id}/`, {method: 'PATCH', body}),
  remove: (id) => request(`/api/users/${id}/`, {method: 'DELETE'}),
};

export const coursesApi = {
  list: (params) => request(`/api/courses/${qs(params)}`),
  create: (body) => request('/api/courses/', {method: 'POST', body}),
  update: (id, body) => request(`/api/courses/${id}/`, {method: 'PATCH', body}),
  remove: (id) => request(`/api/courses/${id}/`, {method: 'DELETE'}),
};

export const classesApi = {
  list: (course) => request(`/api/classes/${qs({course})}`),
  create: (body) => request('/api/classes/', {method: 'POST', body}),
  remove: (id) => request(`/api/classes/${id}/`, {method: 'DELETE'}),
  transfer: (id, teacher) => request(`/api/classes/${id}/transfer`, {method: 'POST', body: {teacher}}),
  end: (id) => request(`/api/classes/${id}/end`, {method: 'POST'}),
  members: (id) => request(`/api/classes/${id}/members`),
  lookup: (id, codes) => request(`/api/classes/${id}/students/lookup`, {method: 'POST', body: {student_codes: codes}}),
  addMembers: (id, codes, move = false) => request(`/api/classes/${id}/members`, {method: 'POST', body: {student_codes: codes, move}}),
  moveMember: (id, studentId, target) => request(`/api/classes/${id}/members/${studentId}/move`, {method: 'POST', body: {target_class: target}}),
  removeMember: (id, studentId) => request(`/api/classes/${id}/members/${studentId}`, {method: 'DELETE'}),
  sendRequest: (id, codes) => request(`/api/classes/${id}/member-requests`, {method: 'POST', body: {student_codes: codes}}),
  requests: (id) => request(`/api/classes/${id}/member-requests`),
};

export const requestsApi = {
  list: (params) => request(`/api/member-requests/${qs(params)}`),
  count: () => request('/api/member-requests/pending-count'),
  approve: (itemIds, move = false) => request('/api/member-requests/approve', {method: 'POST', body: {item_ids: itemIds, move}}),
  reject: (itemIds, reason) => request('/api/member-requests/reject', {method: 'POST', body: {item_ids: itemIds, reason}}),
};

export const documentsApi = {
  list: (params) => request(`/api/documents/${qs(params)}`),
  upload: (formData) => request('/api/documents/', {method: 'POST', body: formData}),
  sharing: (id, isPublic, classIds) => request(`/api/documents/${id}/sharing`, {method: 'PUT', body: {is_public: isPublic, class_ids: classIds}}),
  remove: (id) => request(`/api/documents/${id}/`, {method: 'DELETE'}),
  process: (id) => request(`/api/documents/${id}/process/`, {method: 'POST'}),
  viewPath: (id) => `/api/documents/${id}/view`,
  downloadPath: (id) => `/api/documents/${id}/download`,
};

export const chatApi = {
  conversations: (course) => request(`/api/chat/conversations/${qs({course})}`),
  remove: (id) => request(`/api/chat/conversations/${id}/`, {method: 'DELETE'}),
  messages: (id) => request(`/api/chat/conversations/${id}/messages/`),
  send: (body, onEvent) => streamPost('/api/chat/stream/', body, onEvent),
};

export const quizzesApi = {
  list: (params) => request(`/api/quizzes/${qs(params)}`),
  create: (body) => request('/api/quizzes/', {method: 'POST', body}),
  get: (id) => request(`/api/quizzes/${id}/`),
  update: (id, body) => request(`/api/quizzes/${id}/`, {method: 'PATCH', body}),
  remove: (id) => request(`/api/quizzes/${id}/`, {method: 'DELETE'}),
  sharing: (id, isPublic, classIds, confirm = false) =>
    request(`/api/quizzes/${id}/sharing`, {method: 'PUT', body: {is_public: isPublic, class_ids: classIds, confirm}}),
  saveQuestions: (id, questions) => request(`/api/quizzes/${id}/questions/`, {method: 'PUT', body: questions}),
  uploadImage: (id, formData) => request(`/api/quizzes/${id}/images/`, {method: 'POST', body: formData}),
  imagePath: (name) => `/api/quizzes/images/${name}`,
  generate: (body, onEvent) => streamPost('/api/quizzes/generate/', body, onEvent),
  results: (id, classId) => request(`/api/quizzes/${id}/results/${qs({class: classId})}`),
  start: (id) => request(`/api/quizzes/${id}/start/`, {method: 'POST'}),
  myAttempts: (id) => request(`/api/quizzes/${id}/my-attempts/`),
};

export const attemptsApi = {
  get: (id) => request(`/api/quiz-attempts/${id}/`),
  answer: (id, questionId, chosen) => request(`/api/quiz-attempts/${id}/answer/`, {method: 'PATCH', body: {question_id: questionId, chosen}}),
  submit: (id) => request(`/api/quiz-attempts/${id}/submit/`, {method: 'POST'}),
};

export const examsApi = {
  periods: () => request('/api/exams/periods/'),
  createPeriod: (body) => request('/api/exams/periods/', {method: 'POST', body}),
  removePeriod: (id) => request(`/api/exams/periods/${id}/`, {method: 'DELETE'}),
  calendar: (period, from, to) => request(`/api/exams/calendar/${qs({period, from, to})}`),
  sessions: (period, course) => request(`/api/exams/sessions/${qs({period, course})}`),
  createSession: (body) => request('/api/exams/sessions/', {method: 'POST', body}),
  updateSession: (id, body) => request(`/api/exams/sessions/${id}/`, {method: 'PATCH', body}),
  removeSession: (id) => request(`/api/exams/sessions/${id}/`, {method: 'DELETE'}),
};

export const importPaths = {
  teachers: {template: '/api/users/import/template/?role=TEACHER', upload: '/api/users/import/?role=TEACHER', file: 'mau_giao_vien.xlsx'},
  students: {template: '/api/users/import/template/?role=STUDENT', upload: '/api/users/import/?role=STUDENT', file: 'mau_sinh_vien.xlsx'},
  courses: {template: '/api/courses/import/template/', upload: '/api/courses/import/', file: 'mau_mon_hoc.xlsx'},
  classes: (courseId) => ({template: `/api/courses/${courseId}/classes/import/template/`, upload: `/api/courses/${courseId}/classes/import/`, file: 'mau_lop.xlsx'}),
  members: (classId) => ({template: `/api/classes/${classId}/members/import/template/`, upload: `/api/classes/${classId}/members/import/`, file: 'mau_sv_cua_lop.xlsx'}),
};
