// Кабинет сотрудников (админ, поликлиника, врач, волонтёр) и разделы «Врач» / «Волонтёры» у родных.
// Контракт — backend/app/schemas_pro.py. Демо-режима без сервера здесь нет.

import { http } from './index'
import type { Lang, PhoneStatus } from './types'

export type Role = 'admin' | 'clinic' | 'doctor' | 'volunteer'
export type StaffStatus = 'active' | 'pending' | 'blocked'
export type FileKind = 'analysis' | 'conclusion' | 'referral' | 'other'
export type ApptKind = 'visit' | 'referral' | 'test'
export type ApptStatus = 'planned' | 'done' | 'canceled' | 'missed'
export type HelpKind = 'walk' | 'shopping' | 'company' | 'meds' | 'call' | 'home'
export type LinkStatus = 'requested' | 'active' | 'declined' | 'ended'
export type VisitStatus = 'pending' | 'confirmed' | 'rejected'

export interface Staff {
  id: number; role: Role; status: StaffStatus; clinic_id: number | null; clinic_name: string | null
  name: string; specialty: string; login: string | null; phone: string; district: string; about: string
  telegram_linked: boolean; verified_at: string | null; last_login_at: string | null; created_at: string
}
export interface StaffAuth { token: string; staff: Staff }
export interface NewPassword { staff: Staff; password: string }
export interface ClinicBrief { id: number; name: string; city: string; district: string }
export interface Clinic extends ClinicBrief {
  address: string; phone: string; active: boolean; doctors: number; patients: number; volunteers: number; created_at: string
}
export interface AdminStats {
  families: number; clinics: number; doctors: number; patients: number; volunteers_active: number
  volunteers_pending: number; prescriptions_active: number; appointments_upcoming: number
  help_requests_open: number; certificates: number; events_24h: Record<string, number>; rls: boolean
}
export interface PatientBrief {
  family_id: number; elder_name: string; birth_year: number | null; diagnosis: string
  doctor_id: number | null; doctor_name: string | null; clinic_id: number; clinic_name: string
  phone_status: PhoneStatus; missed_week: number; next_appointment: string | null; created_at: string
}
export interface MedCard {
  birth_year: number | null; diagnosis: string; stage: string; allergies: string; chronic: string; notes: string
  blood_type: string; updated_at?: string | null; updated_by_name?: string | null
}
export interface Prescription {
  id: number; drug: string; dose: string; times: string[]; instructions: string; start_date: string
  end_date: string | null; to_buy: boolean; bought_at: string | null; bought_by: string | null; active: boolean
  doctor_name: string | null; task_ids: number[]; taken_week: number; missed_week: number; created_at: string
}
export interface MedFile { id: number; kind: FileKind; title: string; url: string | null; mime: string; author: string | null; created_at: string }
export interface Appointment {
  id: number; kind: ApptKind; title: string; place: string; at: string; notes: string; status: ApptStatus
  doctor_name: string | null; clinic_name: string | null; family_id: number; elder_name?: string | null
}
export interface RelativeBrief { id: number; name: string; relation: string; phone: string | null; telegram_linked: boolean }
export interface Patient {
  patient: PatientBrief; card: MedCard; relatives: RelativeBrief[]; family_code: string
  adherence: { date: string; done: number; missed: number }[]
  prescriptions: Prescription[]; appointments: Appointment[]; files: MedFile[]
}
export interface Care {
  clinics: ClinicBrief[]; doctors: { id: number; name: string; specialty: string; clinic_name: string }[]
  card: MedCard | null; prescriptions: Prescription[]; to_buy: Prescription[]; appointments: Appointment[]; files: MedFile[]
}
export interface HelpRequest { id: number; district: string; kinds: HelpKind[]; note: string; status: 'open' | 'matched' | 'closed'; created_at: string; offered: boolean }
export interface Visit { id: number; link_id: number; day: string; note: string; status: VisitStatus; counted: boolean; created_at: string }
export interface FamilyLink {
  id: number; status: LinkStatus; message: string; request_id: number | null; consent_at: string | null; created_at: string
  visits: Visit[]
  volunteer: { id: number; name: string; district: string; about: string; verified: boolean; clinic_name: string | null; phone: string | null; confirmed_days: number }
}
export interface VolunteerLink {
  id: number; status: LinkStatus; message: string; request: HelpRequest | null; visits: Visit[]; created_at: string
  elder: { elder_name: string; home_address: string | null; language: Lang; relatives: RelativeBrief[]; today: { time: string; title: string; type: string; status: string }[] } | null
}
export interface Certificate { code: string; volunteer_name: string; clinic_name: string; days: number; period_start: string; period_end: string; issued_at: string; valid: boolean }
export type RatingLevel = 'gold' | 'silver' | 'bronze' | 'starter'
export interface RatingRow { rank: number; volunteer_id: number; name: string; district: string; clinic_name: string; days: number; families: number; certificates: number; level: RatingLevel }
export interface Rating { rows: RatingRow[]; volunteers: number; total_days: number }
export interface Progress { confirmed_days: number; pending_days: number; goal: number; can_issue: boolean; certificates: Certificate[] }

export interface NewPatientIn {
  elder_name: string; language: Lang; tz: string; birth_year?: number | null; diagnosis: string
  relative_name: string; relation: string; relative_phone?: string | null; doctor_id?: number | null
  clinic_id?: number | null; consent: boolean
}
export interface PrescriptionIn { drug: string; dose: string; times: string[]; days?: number | null; instructions: string; to_buy: boolean; urgent: boolean }
export interface AppointmentIn { kind: ApptKind; title: string; place: string; at: string; notes: string; remind: boolean }

const q = (o: Record<string, string | number | boolean | null | undefined>) => {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(o)) if (v !== undefined && v !== null && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}
const upload = (file: Blob, name: string, title: string, kind: FileKind) => {
  const f = new FormData()
  f.append('file', file, name)
  f.append('title', title)
  f.append('kind', kind)
  return f
}

export const pro = {
  login: (login: string, password: string) => http<StaffAuth>('POST', '/api/pro/login', { login, password }),
  loginTelegram: (init_data: string) => http<StaffAuth | { ok: false }>('POST', '/api/pro/login/telegram', { init_data }),
  publicClinics: () => http<{ clinics: ClinicBrief[] }>('GET', '/api/pro/clinics/public'),
  signup: (body: { name: string; login: string; password: string; phone: string; district: string; clinic_id: number; about: string; init_data?: string; consent: boolean }) =>
    http<StaffAuth>('POST', '/api/pro/volunteers/signup', body),
  me: () => http<Staff>('GET', '/api/pro/me'),
  changePassword: (old_password: string, new_password: string) => http<void>('POST', '/api/pro/me/password', { old_password, new_password }),
  linkTelegram: (init_data: string) => http<Staff>('POST', '/api/pro/me/telegram', { init_data }),

  stats: () => http<AdminStats>('GET', '/api/pro/admin/stats'),
  clinics: () => http<Clinic[]>('GET', '/api/pro/clinics'),
  createClinic: (body: { name: string; city: string; district: string; address: string; phone: string; login?: string; account_name?: string }) =>
    http<{ clinic: Clinic; account: NewPassword | null }>('POST', '/api/pro/clinics', body),
  patchClinic: (id: number, body: Partial<Pick<Clinic, 'name' | 'city' | 'district' | 'address' | 'phone' | 'active'>>) => http<Clinic>('PATCH', `/api/pro/clinics/${id}`, body),
  staff: (f: { role?: Role; status?: StaffStatus; clinic_id?: number } = {}) => http<Staff[]>('GET', `/api/pro/staff${q(f)}`),
  createStaff: (body: { role: Role; name: string; login: string; clinic_id?: number | null; specialty?: string; phone?: string }) => http<NewPassword>('POST', '/api/pro/staff', body),
  patchStaff: (id: number, body: Partial<Pick<Staff, 'role' | 'status' | 'clinic_id' | 'name' | 'specialty' | 'phone' | 'district'>>) => http<Staff>('PATCH', `/api/pro/staff/${id}`, body),
  resetPassword: (id: number) => http<NewPassword>('POST', `/api/pro/staff/${id}/reset-password`),
  verifyVolunteer: (id: number, action: 'approve' | 'block') => http<Staff>('POST', `/api/pro/staff/${id}/verify`, { action }),

  patients: (f: { mine?: boolean; clinic_id?: number } = {}) => http<PatientBrief[]>('GET', `/api/pro/patients${q(f)}`),
  createPatient: (body: NewPatientIn) => http<{ patient: PatientBrief; family_code: string }>('POST', '/api/pro/patients', body),
  attachPatient: (code: string, clinic_id?: number | null) => http<{ patient: PatientBrief; family_code: string }>('POST', '/api/pro/patients/attach', { code, clinic_id }),
  patient: (id: number) => http<Patient>('GET', `/api/pro/patients/${id}`),
  detachPatient: (id: number) => http<void>('DELETE', `/api/pro/patients/${id}`),
  setDoctor: (id: number, doctor_id: number | null) => http<PatientBrief>('PUT', `/api/pro/patients/${id}/doctor${q({ doctor_id })}`),
  saveCard: (id: number, body: MedCard) => http<MedCard>('PUT', `/api/pro/patients/${id}/card`, body),
  prescribe: (id: number, body: PrescriptionIn) => http<Prescription>('POST', `/api/pro/patients/${id}/prescriptions`, body),
  patchPrescription: (id: number, body: { active?: boolean; to_buy?: boolean }) => http<Prescription>('PATCH', `/api/pro/prescriptions/${id}`, body),
  uploadFile: (id: number, file: Blob, name: string, title: string, kind: FileKind) => http<MedFile>('POST', `/api/pro/patients/${id}/files`, upload(file, name, title, kind)),
  deleteFile: (id: number) => http<void>('DELETE', `/api/pro/files/${id}`),
  createAppointment: (id: number, body: AppointmentIn) => http<Appointment>('POST', `/api/pro/patients/${id}/appointments`, body),
  patchAppointment: (id: number, body: { status?: ApptStatus; at?: string; place?: string; notes?: string }) => http<Appointment>('PATCH', `/api/pro/appointments/${id}`, body),
  agenda: (days = 7) => http<Appointment[]>('GET', `/api/pro/agenda${q({ days })}`),

  helpRequests: () => http<HelpRequest[]>('GET', '/api/pro/volunteer/requests'),
  offer: (id: number, message: string) => http<VolunteerLink>('POST', `/api/pro/volunteer/requests/${id}/offer`, { message }),
  links: () => http<VolunteerLink[]>('GET', '/api/pro/volunteer/links'),
  visit: (linkId: number, note: string) => http<Visit>('POST', `/api/pro/volunteer/links/${linkId}/visits`, { note }),
  progress: () => http<Progress>('GET', '/api/pro/volunteer/progress'),
  issueCertificate: () => http<Certificate>('POST', '/api/pro/volunteer/certificates'),
}

// Кабинет родственника
export const careApi = {
  care: () => http<Care>('GET', '/api/care'),
  bought: (id: number) => http<Prescription>('POST', `/api/care/prescriptions/${id}/bought`),
  upload: (file: Blob, name: string, title: string, kind: FileKind) => http<MedFile>('POST', '/api/care/files', upload(file, name, title, kind)),
  deleteFile: (id: number) => http<void>('DELETE', `/api/care/files/${id}`),
  volunteers: () => http<{ requests: HelpRequest[]; links: FamilyLink[] }>('GET', '/api/volunteers'),
  createRequest: (body: { district: string; kinds: HelpKind[]; note: string }) => http<HelpRequest>('POST', '/api/volunteers/requests', body),
  patchRequest: (id: number, body: { status?: 'open' | 'closed' }) => http<HelpRequest>('PATCH', `/api/volunteers/requests/${id}`, body),
  linkAction: (id: number, action: 'accept' | 'decline' | 'end') => http<{ requests: HelpRequest[]; links: FamilyLink[] }>('POST', `/api/volunteers/links/${id}`, { action }),
  reviewVisit: (id: number, action: 'confirm' | 'reject') => http<Visit>('POST', `/api/volunteers/visits/${id}`, { action }),
  certificate: (code: string) => http<Certificate>('GET', `/api/certificates/${encodeURIComponent(code)}`),
  rating: () => http<Rating>('GET', '/api/volunteers/rating'),
}

/** Код ошибки API (body.error.code). */
export function errorCode(e: unknown): string | undefined {
  return (e as { body?: { error?: { code?: string } } })?.body?.error?.code
}
