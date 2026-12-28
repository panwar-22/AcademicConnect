export type SelfAssignableRole = "EXPERT" | "INSTITUTION" | "COMMUNITY";
export type UserRole = SelfAssignableRole | "PLATFORM_ADMIN";

export interface HealthResponse {
  status: string;
  service: string;
  environment: string;
  version: string;
  registration_enabled?: boolean;
  email_enabled?: boolean;
  storage_enabled?: boolean;
}

export interface VerificationClaimSummary {
  claim_type: string;
  status: "UNVERIFIED" | "PENDING" | "UNDER_REVIEW" | "VERIFIED" | "REJECTED";
  reviewed_at: string | null;
}

export interface UserMe {
  id: string;
  email: string;
  full_name: string;
  is_email_verified: boolean;
  roles: UserRole[];
  verification_claims: VerificationClaimSummary[];
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserMe;
}

export interface MessageResponse {
  message: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: unknown;
    request_id: string | null;
  };
}

export interface Category {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  sort_order: number;
}

export interface Skill {
  id: string;
  name: string;
  slug: string;
  category_id: string | null;
}

export type SkillStatus = "PENDING" | "APPROVED" | "REJECTED";

export interface SkillSuggestion {
  id: string;
  name: string;
  normalized_name: string;
  slug: string;
  category_id: string | null;
  status: SkillStatus;
  is_active: boolean;
  suggested_by_user_id: string | null;
  reviewed_by_user_id: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  created_at: string;
}

export type WorkMode = "ONLINE" | "OFFLINE" | "HYBRID";
export type FeeType = "FIXED" | "PER_HOUR" | "PER_DAY" | "PER_SESSION" | "NEGOTIABLE";
export type AvailabilityStatus = "AVAILABLE" | "LIMITED" | "UNAVAILABLE";
export type OrgKind = "INSTITUTION" | "COMMUNITY";
export type OrgMemberRole = "OWNER" | "ADMIN" | "MEMBER" | "AFFILIATE";
export type DocumentPurpose =
  | "CV"
  | "DEGREE"
  | "ID_PROOF"
  | "AFFILIATION_LETTER"
  | "INSTITUTION_REG"
  | "COMMUNITY_REG"
  | "LOGO"
  | "AVATAR"
  | "OTHER";

export interface ExpertProfilePublic {
  id: string;
  slug: string;
  full_name: string;
  headline: string;
  bio: string | null;
  qualification: string;
  current_organization: string | null;
  years_experience: number;
  areas_of_expertise: string[];
  skills: Skill[];
  city: string;
  state: string;
  work_mode: WorkMode;
  expected_fee: number | null;
  fee_type: FeeType;
  availability_status: AvailabilityStatus;
  linkedin_url: string | null;
  portfolio_urls: string[];
  is_public: boolean;
  verification_claims: VerificationClaimSummary[];
  created_at: string;
  updated_at: string;
}

export interface ExpertProfilePrivate extends ExpertProfilePublic {
  user_id: string;
  email: string;
  pin_code: string | null;
  avatar_document_id: string | null;
  cv_document_id: string | null;
}

export interface OrganizationPublic {
  id: string;
  slug: string;
  org_kind: OrgKind;
  org_type: string;
  name: string;
  description: string | null;
  website: string | null;
  city: string;
  state: string;
  is_public: boolean;
  verification_claims: VerificationClaimSummary[];
  created_at: string;
  updated_at: string;
}

export interface OrganizationPrivate extends OrganizationPublic {
  official_email: string | null;
  phone: string | null;
  address: string | null;
  pin_code: string | null;
  logo_document_id: string | null;
  contact_person_name: string | null;
  contact_designation: string | null;
  my_member_role: OrgMemberRole | null;
}

export interface OrganizationMember {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  member_role: OrgMemberRole;
  status: string;
  joined_at: string | null;
}

export interface DocumentItem {
  id: string;
  doc_purpose: DocumentPurpose;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  sha256_checksum: string;
  scan_status: string;
  visibility: string;
  expert_profile_id: string | null;
  organization_id: string | null;
  claim_id: string | null;
  created_at: string;
}

export interface VerificationClaim {
  id: string;
  claim_type: string;
  status: "UNVERIFIED" | "PENDING" | "UNDER_REVIEW" | "VERIFIED" | "REJECTED";
  subject_user_id: string | null;
  expert_profile_id: string | null;
  organization_id: string | null;
  submitted_at: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  evidence_summary: { document_count?: number; note?: string | null } | null;
  created_at: string;
}

export type ServiceStatus = "DRAFT" | "PUBLISHED" | "UNPUBLISHED";
export type RequirementStatus = "DRAFT" | "PUBLISHED" | "PAUSED" | "CLOSED" | "EXPIRED";

export interface ExpertService {
  id: string;
  expert_profile_id: string;
  expert_slug: string;
  expert_name: string;
  expert_verification_claims: VerificationClaimSummary[];
  category_id: string;
  category_name: string;
  title: string;
  description: string;
  duration_text: string | null;
  expected_fee: number | null;
  fee_type: FeeType;
  city: string | null;
  state: string | null;
  work_mode: WorkMode;
  availability_note: string | null;
  status: ServiceStatus;
  skills: Skill[];
  created_at: string;
  updated_at: string;
}

export interface Requirement {
  id: string;
  organization_id: string;
  organization_name: string;
  organization_kind: OrgKind;
  organization_type: string;
  organization_verification_claims: VerificationClaimSummary[];
  category_id: string;
  category_name: string;
  title: string;
  subject: string;
  description: string;
  qualification_required: string | null;
  min_experience_years: number;
  budget_min: number | null;
  budget_max: number | null;
  fee_type: FeeType;
  city: string;
  state: string;
  work_mode: WorkMode;
  start_date: string | null;
  end_date: string | null;
  application_deadline: string | null;
  positions_count: number;
  status: RequirementStatus;
  published_at: string | null;
  skills: Skill[];
  created_at: string;
  updated_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export type ApplicationStatus =
  | "PENDING"
  | "VIEWED"
  | "SHORTLISTED"
  | "ACCEPTED"
  | "REJECTED"
  | "WITHDRAWN";

export interface ApplicationItem {
  id: string;
  requirement_id: string;
  requirement_title: string;
  organization_name: string;
  expert_profile_id: string;
  expert_slug: string;
  expert_name: string;
  attempt_number: number;
  previous_application_id: string | null;
  proposal: string;
  proposed_fee: number | null;
  availability_confirmed: boolean;
  status: ApplicationStatus;
  status_changed_at: string;
  withdrawn_at: string | null;
  created_at: string;
  updated_at: string;
}

export type InvitationStatus = "PENDING" | "ACCEPTED" | "DECLINED" | "WITHDRAWN";

export interface InvitationItem {
  id: string;
  organization_id: string;
  organization_name: string;
  expert_profile_id: string;
  expert_slug: string;
  expert_name: string;
  requirement_id: string | null;
  requirement_title: string | null;
  message: string;
  proposed_budget: number | null;
  proposed_start_date: string | null;
  proposed_end_date: string | null;
  status: InvitationStatus;
  responded_at: string | null;
  created_at: string;
}

export type ConnectionStatus = "PENDING" | "ACCEPTED" | "REJECTED";

export interface ConnectionItem {
  id: string;
  requester_user_id: string;
  recipient_user_id: string;
  peer_user_id: string;
  peer_name: string;
  peer_email: string | null;
  status: ConnectionStatus;
  note: string | null;
  direction: "SENT" | "RECEIVED";
  responded_at: string | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  notification_type: string;
  title: string;
  body: string;
  entity_type: string | null;
  entity_id: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  unread_count: number;
}
