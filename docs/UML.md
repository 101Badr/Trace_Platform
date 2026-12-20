# UML — مفقود | TRACE

مخطط الموديلات المستخدمة في المشروع، والعلاقات بينها، وحقول كل موديل.
المخطط مولَّد تلقائياً من الموديلات الحقيقية (`<app>/models.py`)، فهو مطابق للكود.

- `User` هو موديل المستخدم الجاهز في Django (`django.contrib.auth`).
- قراءة العلاقات: `A "1" <-- "*" B : field` تعني أن كل `B` يشير إلى `A` واحد عبر الحقل `field`، و`A` الواحد له عدة `B`.
- كل البيانات معزولة لكل مؤسسة: أغلب الموديلات تحمل `organization` كمفتاح أجنبي.

## 1. مخطط الموديلات والعلاقات

```mermaid
classDiagram
    direction TB
    class User {
        <<django.contrib.auth>>
        +id id
        +str username
        +str email
        +str first_name
        +str last_name
        +password_hash password
    }
    %% ---------------- accounts
    class Organization {
        <<accounts>>
        +id id
        +str name
        +slug slug
        +OrganizationType organization_type
        +file logo
        +str email
        +str phone
        +str address
        +str join_code
        +bool allow_member_join
        +bool is_demo
        +bool is_active
        +datetime created_at
        +datetime updated_at
    }
    class Membership {
        <<accounts>>
        +id id
        +ForeignKey~User~ user
        +ForeignKey~Organization~ organization
        +Role role
        +bool is_active
        +datetime created_at
    }
    class UserProfile {
        <<accounts>>
        +id id
        +OneToOne~User~ user
        +str phone
        +file avatar
        +ForeignKey~Organization~ active_organization
        +datetime created_at
        +datetime updated_at
    }
    class Invitation {
        <<accounts>>
        +id id
        +ForeignKey~Organization~ organization
        +str email
        +Role role
        +str token
        +ForeignKey~User~ created_by
        +ForeignKey~User~ accepted_by
        +datetime accepted_at
        +datetime expires_at
        +datetime created_at
    }
    %% ---------------- reports
    class Category {
        <<reports>>
        +id id
        +ForeignKey~Organization~ organization
        +str name
        +CategoryKind kind
        +str icon
        +bool is_active
    }
    class Location {
        <<reports>>
        +id id
        +ForeignKey~Organization~ organization
        +str name
        +str building
        +str floor
        +decimal latitude
        +decimal longitude
        +int map_x
        +int map_y
        +bool is_storage
        +bool is_active
    }
    class Report {
        <<reports>>
        +id id
        +ForeignKey~Organization~ organization
        +ForeignKey~User~ reporter
        +str reference_number
        +ReportType report_type
        +str title
        +ForeignKey~Category~ category
        +text description
        +Color color
        +str brand
        +ForeignKey~Location~ location
        +str location_details
        +datetime event_datetime
        +ReportStatus status
        +str distinguishing_marks
        +text private_details
        +str storage_location
        +datetime received_at
        +bool is_demo
        +datetime created_at
        +datetime updated_at
    }
    class ReportImage {
        <<reports>>
        +id id
        +ForeignKey~Report~ report
        +file image
        +datetime created_at
    }
    %% ---------------- matching
    class Match {
        <<matching>>
        +id id
        +ForeignKey~Organization~ organization
        +ForeignKey~Report~ lost_report
        +ForeignKey~Report~ found_report
        +decimal score
        +json score_breakdown
        +decimal data_completeness
        +str algorithm_version
        +MatchStatus status
        +ForeignKey~User~ reviewed_by
        +text review_notes
        +datetime created_at
        +datetime updated_at
    }
    class Claim {
        <<matching>>
        +id id
        +ForeignKey~Match~ match
        +ForeignKey~Report~ found_report
        +ForeignKey~User~ claimant
        +text ownership_description
        +text hidden_details
        +file proof_file
        +ClaimStatus status
        +text decision_reason
        +datetime submitted_at
        +ForeignKey~User~ reviewed_by
        +datetime reviewed_at
    }
    class Verification {
        <<matching>>
        +id id
        +OneToOne~Claim~ claim
        +ForeignKey~User~ reviewer
        +text verification_notes
        +json checklist_results
        +bool is_approved
        +datetime verified_at
    }
    class Handover {
        <<matching>>
        +id id
        +OneToOne~Claim~ claim
        +OneToOne~Report~ found_report
        +ForeignKey~User~ handed_over_by
        +ForeignKey~User~ received_by
        +str recipient_name
        +bool identity_checked
        +datetime handover_datetime
        +text notes
        +datetime created_at
    }
    class ActivityLog {
        <<matching>>
        +id id
        +ForeignKey~Organization~ organization
        +ForeignKey~User~ user
        +ForeignKey~Report~ report
        +ForeignKey~Match~ match
        +ActivityAction action
        +str description
        +datetime created_at
    }
    class Notification {
        <<matching>>
        +id id
        +ForeignKey~User~ recipient
        +ForeignKey~Organization~ organization
        +str title
        +str message
        +str link
        +bool is_read
        +datetime created_at
    }
    User "1" <-- "*" Membership : user
    Organization "1" <-- "*" Membership : organization
    User "1" <-- "1" UserProfile : user
    Organization "0..1" <-- "*" UserProfile : active_organization
    Organization "1" <-- "*" Invitation : organization
    User "0..1" <-- "*" Invitation : created_by
    User "0..1" <-- "*" Invitation : accepted_by
    Organization "1" <-- "*" Category : organization
    Organization "1" <-- "*" Location : organization
    Organization "1" <-- "*" Report : organization
    User "1" <-- "*" Report : reporter
    Category "1" <-- "*" Report : category
    Location "0..1" <-- "*" Report : location
    Report "1" <-- "*" ReportImage : report
    Organization "1" <-- "*" Match : organization
    Report "1" <-- "*" Match : lost_report
    Report "1" <-- "*" Match : found_report
    User "0..1" <-- "*" Match : reviewed_by
    Match "1" <-- "*" Claim : match
    Report "1" <-- "*" Claim : found_report
    User "1" <-- "*" Claim : claimant
    User "0..1" <-- "*" Claim : reviewed_by
    Claim "1" <-- "1" Verification : claim
    User "1" <-- "*" Verification : reviewer
    Claim "1" <-- "1" Handover : claim
    Report "1" <-- "1" Handover : found_report
    User "1" <-- "*" Handover : handed_over_by
    User "1" <-- "*" Handover : received_by
    Organization "1" <-- "*" ActivityLog : organization
    User "0..1" <-- "*" ActivityLog : user
    Report "0..1" <-- "*" ActivityLog : report
    Match "0..1" <-- "*" ActivityLog : match
    User "1" <-- "*" Notification : recipient
    Organization "1" <-- "*" Notification : organization
```

## 2. القيم الثابتة (Choices)

```mermaid
classDiagram
    class OrganizationType {
        <<enumeration>>
        AIRPORT
        UNIVERSITY
        HOTEL
        HOSPITAL
        SCHOOL
        MALL
        TRANSIT
        EVENTS
        OTHER
    }
    class Role {
        <<enumeration>>
        ADMIN
        STAFF
        REVIEWER
        MEMBER
    }
    class CategoryKind {
        <<enumeration>>
        BAGS
        PHONES
        ELECTRONICS
        AUDIO
        WALLETS
        KEYS
        WATCHES
        EYEWEAR
        JEWELRY
        DOCUMENTS
        CLOTHING
        OTHER
    }
    class ReportType {
        <<enumeration>>
        LOST
        FOUND
    }
    class Color {
        <<enumeration>>
        BLACK
        WHITE
        GREY
        SILVER
        GOLD
        BLUE
        NAVY
        RED
        GREEN
        BROWN
        BEIGE
        PINK
        PURPLE
        YELLOW
        ORANGE
        MULTI
    }
    class ReportStatus {
        <<enumeration>>
        OPEN
        UNDER_REVIEW
        MATCHED
        VERIFIED
        RETURNED
        CLOSED
    }
    class MatchStatus {
        <<enumeration>>
        SUGGESTED
        UNDER_REVIEW
        CONFIRMED
        REJECTED
        CLOSED
    }
    class ClaimStatus {
        <<enumeration>>
        PENDING
        NEEDS_INFO
        APPROVED
        REJECTED
        COMPLETED
    }
    class ActivityAction {
        <<enumeration>>
        REPORT_CREATED
        REPORT_UPDATED
        REPORT_DELETED
        STATUS_CHANGED
        MATCH_FOUND
        MATCH_REVIEW
        MATCH_CONFIRMED
        MATCH_REJECTED
        INFO_REQUESTED
        CLAIM_SUBMITTED
        CLAIM_APPROVED
        CLAIM_REJECTED
        HANDOVER
        MEMBER_CHANGED
        SETTINGS_CHANGED
    }
```

## 3. حقول كل موديل

### accounts: الحسابات والمؤسسات

#### Organization

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `name` | CharField |  |
| `slug` | SlugField | unique |
| `organization_type` | CharField (choices: OrganizationType) |  |
| `logo` | FileField |  |
| `email` | CharField |  |
| `phone` | CharField |  |
| `address` | CharField |  |
| `join_code` | CharField | unique |
| `allow_member_join` | BooleanField |  |
| `is_demo` | BooleanField |  |
| `is_active` | BooleanField |  |
| `created_at` | DateTimeField |  |
| `updated_at` | DateTimeField |  |

#### Membership

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `user` | ForeignKey | ForeignKey → User (on_delete=CASCADE) |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `role` | CharField (choices: Role) |  |
| `is_active` | BooleanField |  |
| `created_at` | DateTimeField |  |

القيود: `unique_membership_per_org`: unique (user, organization)

#### UserProfile

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `user` | OneToOne | OneToOne → User (on_delete=CASCADE) |
| `phone` | CharField |  |
| `avatar` | FileField |  |
| `active_organization` | ForeignKey | ForeignKey → Organization (on_delete=SET_NULL, null) |
| `created_at` | DateTimeField |  |
| `updated_at` | DateTimeField |  |

#### Invitation

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `email` | CharField |  |
| `role` | CharField (choices: Role) |  |
| `token` | CharField | unique |
| `created_by` | ForeignKey | ForeignKey → User (on_delete=SET_NULL, null) |
| `accepted_by` | ForeignKey | ForeignKey → User (on_delete=SET_NULL, null) |
| `accepted_at` | DateTimeField |  |
| `expires_at` | DateTimeField |  |
| `created_at` | DateTimeField |  |

### reports: البلاغات

#### Category

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `name` | CharField |  |
| `kind` | CharField (choices: CategoryKind) |  |
| `icon` | CharField |  |
| `is_active` | BooleanField |  |

القيود: `unique_category_name_per_org`: unique (organization, name)

#### Location

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `name` | CharField |  |
| `building` | CharField |  |
| `floor` | CharField |  |
| `latitude` | DecimalField |  |
| `longitude` | DecimalField |  |
| `map_x` | PositiveSmallIntegerField |  |
| `map_y` | PositiveSmallIntegerField |  |
| `is_storage` | BooleanField |  |
| `is_active` | BooleanField |  |

القيود: `unique_location_name_per_org`: unique (organization, name) · `location_latitude_range`: check (-90 ≤ latitude ≤ 90) · `location_longitude_range`: check (-180 ≤ longitude ≤ 180)

#### Report

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `reporter` | ForeignKey | ForeignKey → User (on_delete=PROTECT) |
| `reference_number` | CharField | unique |
| `report_type` | CharField (choices: ReportType) |  |
| `title` | CharField |  |
| `category` | ForeignKey | ForeignKey → Category (on_delete=PROTECT) |
| `description` | TextField |  |
| `color` | CharField (choices: Color) |  |
| `brand` | CharField |  |
| `location` | ForeignKey | ForeignKey → Location (on_delete=PROTECT, null) |
| `location_details` | CharField |  |
| `event_datetime` | DateTimeField |  |
| `status` | CharField (choices: ReportStatus) |  |
| `distinguishing_marks` | CharField |  |
| `private_details` | TextField |  |
| `storage_location` | CharField |  |
| `received_at` | DateTimeField |  |
| `is_demo` | BooleanField |  |
| `created_at` | DateTimeField |  |
| `updated_at` | DateTimeField |  |

#### ReportImage

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `report` | ForeignKey | ForeignKey → Report (on_delete=CASCADE) |
| `image` | FileField |  |
| `created_at` | DateTimeField |  |

### matching: المطابقة والاسترجاع

#### Match

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `lost_report` | ForeignKey | ForeignKey → Report (on_delete=CASCADE) |
| `found_report` | ForeignKey | ForeignKey → Report (on_delete=CASCADE) |
| `score` | DecimalField |  |
| `score_breakdown` | JSONField |  |
| `data_completeness` | DecimalField |  |
| `algorithm_version` | CharField |  |
| `status` | CharField (choices: MatchStatus) |  |
| `reviewed_by` | ForeignKey | ForeignKey → User (on_delete=SET_NULL, null) |
| `review_notes` | TextField |  |
| `created_at` | DateTimeField |  |
| `updated_at` | DateTimeField |  |

القيود: `unique_match_pair`: unique (lost_report, found_report) · `match_score_0_100`: check (0 ≤ score ≤ 100) · `match_distinct_reports`: check (lost_report ≠ found_report)

#### Claim

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `match` | ForeignKey | ForeignKey → Match (on_delete=CASCADE) |
| `found_report` | ForeignKey | ForeignKey → Report (on_delete=CASCADE) |
| `claimant` | ForeignKey | ForeignKey → User (on_delete=CASCADE) |
| `ownership_description` | TextField |  |
| `hidden_details` | TextField |  |
| `proof_file` | FileField |  |
| `status` | CharField (choices: ClaimStatus) |  |
| `decision_reason` | TextField |  |
| `submitted_at` | DateTimeField |  |
| `reviewed_by` | ForeignKey | ForeignKey → User (on_delete=SET_NULL, null) |
| `reviewed_at` | DateTimeField |  |

القيود: `one_approved_claim_per_found_item`: unique (found_report) when status in APPROVED/COMPLETED · `one_open_claim_per_match_and_claimant`: unique (match, claimant) when status in PENDING/NEEDS_INFO

#### Verification

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `claim` | OneToOne | OneToOne → Claim (on_delete=CASCADE) |
| `reviewer` | ForeignKey | ForeignKey → User (on_delete=PROTECT) |
| `verification_notes` | TextField |  |
| `checklist_results` | JSONField |  |
| `is_approved` | BooleanField |  |
| `verified_at` | DateTimeField |  |

#### Handover

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `claim` | OneToOne | OneToOne → Claim (on_delete=PROTECT) |
| `found_report` | OneToOne | OneToOne → Report (on_delete=PROTECT) |
| `handed_over_by` | ForeignKey | ForeignKey → User (on_delete=PROTECT) |
| `received_by` | ForeignKey | ForeignKey → User (on_delete=PROTECT) |
| `recipient_name` | CharField |  |
| `identity_checked` | BooleanField |  |
| `handover_datetime` | DateTimeField |  |
| `notes` | TextField |  |
| `created_at` | DateTimeField |  |

#### ActivityLog

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `user` | ForeignKey | ForeignKey → User (on_delete=SET_NULL, null) |
| `report` | ForeignKey | ForeignKey → Report (on_delete=SET_NULL, null) |
| `match` | ForeignKey | ForeignKey → Match (on_delete=SET_NULL, null) |
| `action` | CharField (choices: ActivityAction) |  |
| `description` | CharField |  |
| `created_at` | DateTimeField |  |

#### Notification

| الحقل | النوع | ملاحظات |
|---|---|---|
| `id` | BigAutoField | PK |
| `recipient` | ForeignKey | ForeignKey → User (on_delete=CASCADE) |
| `organization` | ForeignKey | ForeignKey → Organization (on_delete=CASCADE) |
| `title` | CharField |  |
| `message` | CharField |  |
| `link` | CharField |  |
| `is_read` | BooleanField |  |
| `created_at` | DateTimeField |  |
