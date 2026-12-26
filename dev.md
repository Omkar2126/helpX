# MASTER DEVELOPMENT PROMPT — HelpX

You are a senior full-stack engineer, mobile application architect, AI engineer, database designer, cybersecurity specialist, and UI/UX designer.

Build a **fully functional, end-to-end working prototype** of **HelpX**, an AI-powered, location-based community assistance and emergency volunteer coordination platform.

Do not create only UI mockups or a static demonstration. Implement functional mobile applications, backend APIs, authentication, database operations, AI classification, location-based matching, real-time request updates, push notifications, identity verification workflows, admin controls, and volunteer reward points.

The system must be modular, scalable, secure, and designed for future real-world deployment.

## 1. PROJECT OVERVIEW

HelpX connects citizens who need assistance with verified nearby volunteers who can provide suitable help.

The platform must support:

- Daily assistance
- Elderly assistance
- Accessibility support
- Educational assistance
- Digital literacy assistance
- Grocery and household errands
- Navigation and travel guidance
- Safe accompaniment requests
- Specialized assistance requiring verified qualifications
- Emergency SOS requests
- AI-powered request classification
- Location-based volunteer discovery
- Volunteer verification and skill management
- Task acceptance and assignment
- Task tracking and completion
- Feedback and ratings
- Volunteer points, credits, and rewards
- Safety reporting and dispute management
- Administrative verification and moderation

The long-term architecture must support a separate hospital application for verified blood donor discovery, but the initial prototype should prioritize the Citizen App and Volunteer App.

## 2. APPLICATIONS TO DEVELOP

Create three functional interfaces.

### Application A — HelpX Citizen

A separately installable Android application for citizens requesting assistance.

### Application B — HelpX Volunteer

A separately installable Android application for verified students and adult volunteers.

### Application C — HelpX Admin

A secure React web dashboard for identity verification, volunteer management, request monitoring, incident management, and platform administration.

The Citizen and Volunteer applications must have separate package identifiers, separate authentication experiences, and separate interfaces. A user cannot automatically switch between citizen and volunteer roles.

Use a shared backend and shared reusable code where appropriate.

## 3. TECHNOLOGY STACK

Frontend mobile:
- React Native
- Expo
- TypeScript
- Expo Router
- React Query / TanStack Query
- Zustand for client state
- Expo Location
- Expo Notifications
- Expo Image Picker
- Expo Document Picker
- React Native Maps or an equivalent supported mapping solution

Admin frontend:
- React.js
- TypeScript
- Vite
- Tailwind CSS
- React Router
- TanStack Query

Backend:
- Python
- FastAPI
- SQLAlchemy
- Alembic
- Pydantic
- PostgreSQL
- PostGIS
- Redis for caching and background job coordination where necessary

Authentication and notifications:
- Firebase Authentication
- Phone OTP authentication
- Firebase Cloud Messaging / Expo Push Notifications
- Firebase Admin SDK for verifying authentication tokens

AI:
- Python AI integration
- Configurable LLM API provider
- Structured JSON classification
- Rule-based validation and safety filters
- Fallback classification when the AI service is unavailable

Storage:
- Private object storage for identity documents
- Short-lived signed upload/download permissions
- Encryption and access restrictions

Infrastructure:
- Docker Compose
- Environment-based configuration
- Git
- Modular monorepo architecture

Use stable, mutually compatible dependency versions and provide exact installation commands.

## 4. CITIZEN APPLICATION FEATURES

### 4.1 Welcome and onboarding

Create a modern, accessible onboarding experience explaining:

- What HelpX does
- How citizens can request help
- How volunteers are verified
- How emergency assistance works
- How personal information is protected

Include clear login and registration actions.

### 4.2 Citizen authentication

Implement:

- Phone number registration
- OTP verification using Firebase Authentication
- Secure session handling
- Backend verification of Firebase ID tokens
- Automatic session restoration
- Logout
- Account deletion request
- Role-based authorization

After OTP verification, require identity verification before enabling normal assistance requests.

For emergency access, do not block access to official emergency calling options because verification is incomplete.

### 4.3 Citizen identity verification

Implement:

- Identity verification onboarding
- Supported document selection
- Secure document upload
- Upload progress
- Verification status screen
- Pending, approved, rejected, and resubmission states
- Administrative review
- Rejection reason and resubmission workflow

Do not make uploaded documents publicly accessible.

Use fictional documents and test accounts for demonstrations until privacy, legal, and operational safeguards are ready.

Avoid unnecessary collection of sensitive identity numbers. Support document masking/redaction where appropriate.

### 4.4 Citizen home screen

Display:

- Welcome message
- Request Help button
- Prominent SOS button
- Active request card
- Previous requests
- Assistance categories
- Notifications
- Profile access
- Safety information

Use large touch targets and accessible typography.

### 4.5 Create assistance request

Allow citizens to:

- Choose a predefined assistance category
- Select Other
- Enter a natural-language problem description
- Add optional title
- Select preferred assistance time
- Specify whether help is needed immediately or later
- Select location using device GPS or map
- Confirm an approximate public location
- Add additional instructions
- Submit the request

The prototype must support text-based AI classification from the beginning.

Design the data model to support future voice recordings and image attachments.

### 4.6 AI request classification

When the citizen describes a problem, send the text securely to the backend AI classification service.

AI must suggest:

- Assistance category
- Subcategory
- Suggested urgency
- Required volunteer skills
- Risk indicators
- Whether professional assistance may be needed
- Whether additional clarification is required
- A short explanation for the suggested classification

Use a predefined category taxonomy.

Validate all AI outputs against an approved schema.

The AI must not invent volunteer permissions, authorize regulated work, or independently dispatch emergency responders.

Show the suggested category to the citizen and allow correction.

If the AI service fails, provide manual category selection.

### 4.7 Request management

Support request statuses:

- Draft
- Open
- Offers received
- Volunteer confirmed
- In progress
- Awaiting completion confirmation
- Completed
- Canceled
- Expired
- Disputed

Citizens can:

- View their requests
- Edit requests before assignment
- Cancel eligible requests
- Review interested volunteers
- Confirm one volunteer
- Track progress
- Report problems
- Confirm completion
- Provide feedback

### 4.8 Volunteer selection

For ordinary requests, eligible nearby volunteers can express interest.

The citizen sees:

- Volunteer first name
- Verification status
- Relevant verified capability indicator

Do not expose unnecessary personal information.

The citizen can confirm a volunteer.

Prevent multiple active assignments to a single-volunteer request through database transactions and constraints.

Only after confirmation may the assigned volunteer access the necessary precise location.

### 4.9 Active task screen

Display:

- Request details
- Assigned volunteer's limited profile
- Current task status
- Relevant location information
- Cancel or report action
- Safety guidance
- Completion confirmation

Include optional trusted-contact sharing as a future-ready extension.

### 4.10 Completion and feedback

Only the citizen can normally confirm task completion.

Collect:

- Completion confirmation
- Feedback rating
- Optional written feedback
- Safety issue flag

Disputed tasks require administrative review.

### 4.11 Citizen profile

Include:

- Basic account details
- Identity verification status
- Request history
- Notification settings
- Language preferences
- Privacy settings
- Trusted contacts
- Help and support
- Report history
- Logout
- Account deletion request

## 5. VOLUNTEER APPLICATION FEATURES

### 5.1 Volunteer registration

Create separate registration workflows for:

- Student volunteers aged 16 or above
- Adult volunteers aged 18 or above

Student volunteers must undergo college verification.

Adult volunteers must undergo a separate manual identity review.

For volunteers aged 16–17, design guardian consent and institution-supervised participation requirements. The prototype must restrict these accounts to approved low-risk activities and must not allow them to participate in emergency response, night escorts, unsupervised private-home visits, or regulated services.

### 5.2 Volunteer identity verification

Implement:

- Secure document submission
- Student institution selection
- Student enrollment verification workflow
- Adult identity verification workflow
- Administrative review
- Approval and rejection
- Verification expiration and renewal support
- Restricted access before approval

Only approved volunteers can express interest in assistance requests.

### 5.3 Volunteer profile

Include:

- First name
- Volunteer category
- Verification status
- Age eligibility classification
- Selected skills
- Verified qualifications
- Preferred service categories
- Availability
- Service radius
- Completed task count
- Points balance
- Achievement badges
- Task history

Do not publicly expose identity documents, phone numbers, exact home addresses, or sensitive personal data.

### 5.4 Volunteer skills

Allow volunteers to select basic skills such as:

- Grocery assistance
- Digital literacy
- Educational support
- Navigation assistance
- Elderly support
- Accessibility assistance
- Basic household assistance
- Language assistance

Specialized or risky capabilities must require administrative qualification verification.

Do not permit self-declared skills alone to authorize medical, electrical, legal, emergency-response, or other regulated activities.

### 5.5 Availability management

Volunteers can:

- Set themselves available or unavailable
- Configure preferred assistance categories
- Set service radius
- Update approximate operating area
- Pause notifications
- View assigned tasks

Only eligible, available volunteers should appear in matching results.

### 5.6 Nearby request feed

Implement a real location-aware request feed.

Display:

- Request category
- Short description
- Approximate area
- Estimated distance
- Required skills
- Suggested urgency
- Posted time
- Eligibility status

Support:

- Distance filtering
- Category filtering
- Sorting
- Refresh
- Pagination
- Real-time or near-real-time updates

Do not expose precise citizen coordinates before confirmed assignment.

### 5.7 Request details and offers

Volunteers can:

- Open request details
- Check eligibility
- Express interest
- Withdraw interest
- See pending offers
- Receive acceptance or rejection notifications

The backend must recheck eligibility when an offer is submitted.

### 5.8 Active task workflow

After citizen confirmation:

- Mark the task as assigned
- Notify the selected volunteer
- Permit access to necessary task details
- Allow task-start updates
- Allow volunteer to indicate work is finished
- Wait for citizen completion confirmation
- Handle cancellation and disputes

Prevent unauthorized status changes.

### 5.9 Points and rewards

Create a volunteer points system based on:

- Verified task completion
- Approved task duration
- Task difficulty
- Citizen feedback

Use a configurable formula:

Points = Base completion points + Duration points + Difficulty points + Feedback adjustment

Apply caps and anti-fraud rules.

Do not award points automatically when the volunteer merely marks a task finished.

Use a transaction ledger rather than storing only a mutable points balance.

Include:

- Total points
- Points history
- Completed tasks
- Achievement badges
- Leaderboard for opted-in eligible adults
- Future reward redemption interface

Do not gamify emergency response or dangerous tasks.

### 5.10 Volunteer safety

Include:

- Report citizen
- Cancel participation
- Safety concern submission
- Trusted contact options
- Restricted task access
- Account suspension notifications
- Emergency call shortcut

## 6. EMERGENCY SOS SYSTEM

Implement an SOS workflow with two separate components.

### Official emergency assistance

Show a prominent emergency call action.

For an India-based pilot, support the official emergency number 112, with configuration for other jurisdictions.

Use the device's native phone dialer.

Never claim that an ambulance, police unit, or emergency responder has been dispatched unless an authorized integration confirms it.

### Volunteer alerting

Allow eligible citizens to submit an SOS request containing:

- Emergency category
- Short description
- Current location, with explicit consent
- Timestamp
- Request identifier

The backend should:

1. Validate the authenticated requester.
2. Create an SOS event.
3. Identify eligible adult volunteers.
4. Apply safety and qualification filters.
5. Select suitable volunteers within a configurable radius.
6. Queue push notifications.
7. Record delivery attempts and failures.
8. Allow volunteers to acknowledge alerts.
9. Track acknowledgments and escalation status.
10. Notify authorized administrators when escalation conditions are met.

Use real push notification infrastructure, not only simulated UI alerts.

For prototype testing, send live SOS notifications only to explicitly enrolled adult test volunteers.

Do not send uncontrolled public emergency broadcasts.

Do not rely on push notifications as guaranteed delivery.

Provide clear timeout, retry, failure, and fallback states.

Never allow minors to receive emergency-response assignments.

## 7. LOCATION-BASED MATCHING ENGINE

Use PostGIS for geographic matching.

The matching engine must consider:

- Distance
- Volunteer availability
- Verified identity status
- Verified skills
- Task category
- Age restrictions
- Qualification requirements
- Volunteer service radius
- Account suspension status
- Existing task workload

Use a two-stage approach.

Stage 1: Hard eligibility filtering.

Stage 2: Ranking of eligible volunteers.

Distance should influence ranking but never override required qualifications or safety restrictions.

Use approximate public location data for discovery.

Keep precise coordinates in protected database fields.

Implement server-side authorization for exact location access.

## 8. ADMIN DASHBOARD

Build a secure React administrative interface.

### Admin authentication

- Secure admin login
- Role-based access control
- Multi-factor authentication support
- Session expiration
- Audit logging

### Dashboard overview

Display:

- Total citizens
- Total volunteers
- Pending identity verifications
- Approved volunteers
- Open requests
- Active assignments
- Completed tasks
- SOS events
- Safety reports
- Disputes

### Identity verification management

Administrators can:

- Review pending verification submissions
- View authorized private documents
- Approve or reject applications
- Request resubmission
- Record verification reasons
- Revoke verification
- Review verification history

College verification should use a restricted institution-reviewer role rather than unrestricted administrative access.

### Request management

Administrators can:

- View requests
- Review request categories
- Monitor status
- Review flagged content
- Handle expired requests
- Investigate suspicious activity

### Incident and dispute management

Administrators can:

- Review complaints
- Suspend accounts
- Investigate disputes
- Resolve task completion disagreements
- Adjust or reverse points
- Record incident outcomes

### Platform configuration

Allow administrators to configure:

- Assistance categories
- Matching radius
- Notification rules
- Volunteer eligibility rules
- Points calculation settings
- SOS alert test configuration

## 9. DATABASE DESIGN

Use PostgreSQL with PostGIS and UUID primary keys.

Implement at least the following tables:

- accounts
- citizen_profiles
- volunteer_profiles
- institutions
- identity_verifications
- verification_documents
- volunteer_skills
- volunteer_qualifications
- volunteer_availability
- help_categories
- help_requests
- request_locations
- ai_classifications
- request_offers
- assignments
- request_events
- task_feedback
- point_transactions
- achievement_badges
- volunteer_achievements
- notifications
- push_devices
- sos_events
- sos_alert_recipients
- safety_reports
- disputes
- trusted_contacts
- admin_actions
- audit_logs

For every table:

- Define primary keys.
- Define foreign keys.
- Define required fields.
- Add appropriate constraints.
- Add timestamps.
- Add indexes.
- Define deletion and retention behavior.
- Use database transactions for critical state changes.

Generate SQLAlchemy models and Alembic migrations.

Include PostGIS indexes for spatial queries.

Store identity-document metadata in PostgreSQL, but store actual documents in private object storage.

## 10. BACKEND API

Implement versioned REST APIs under `/api/v1`.

Include endpoints for:

Authentication:
- Register account
- Verify Firebase identity token
- Get current user
- Logout/session invalidation where applicable
- Request account deletion

Verification:
- Create verification application
- Request secure document upload
- Submit verification
- Get verification status
- Admin approve/reject
- Request resubmission

Citizen requests:
- Create request
- List own requests
- Get request details
- Update request
- Cancel request
- Confirm volunteer
- Confirm completion
- Submit feedback

AI:
- Classify request text
- Validate suggested category
- Return structured classification

Volunteer:
- Get profile
- Update skills
- Update availability
- Discover nearby eligible requests
- Express interest
- Withdraw offer
- View assigned tasks
- Update task progress
- View points

SOS:
- Create SOS event
- Retrieve SOS status
- Acknowledge alert
- Record notification attempts
- Admin escalation

Administration:
- Dashboard metrics
- Pending verifications
- Verification decisions
- Request monitoring
- Safety reports
- Dispute resolution
- Account restrictions
- Audit logs

Use strict authorization checks on every protected endpoint.

## 11. REAL-TIME NOTIFICATIONS

Implement notifications for:

- Verification submitted
- Verification approved
- Verification rejected
- New eligible nearby request
- Volunteer offer received
- Volunteer selected
- Offer rejected
- Task status changed
- Task completion requested
- Task completed
- Points awarded
- SOS alert
- Safety incident update

Store notifications in the database.

Support push token registration, token rotation, invalid-token cleanup, notification preferences, and delivery-attempt logging.

## 12. UI/UX REQUIREMENTS

Design HelpX with a modern, trustworthy, accessible visual style.

Design principles:

- Clean interface
- Consistent spacing
- Clear typography
- Large buttons
- Minimal complexity
- Accessible contrast
- Light and dark mode
- Responsive layouts
- Clear loading indicators
- Useful empty states
- Error and retry states
- Form validation
- Confirmation dialogs
- Accessibility labels
- Support for English and future Indian regional languages

Suggested visual identity:

- Primary: Deep blue
- Secondary: Teal
- Background: White or soft neutral
- Warning: Amber
- Emergency: Red, reserved for genuine emergency actions
- Success: Green

Use consistent reusable components across both apps while maintaining separate citizen and volunteer experiences.

## 13. SECURITY AND PRIVACY

Implement:

- Firebase ID token verification on the backend
- Role-based access control
- Object-level authorization
- Secure identity-document storage
- File type and size validation
- Malware scanning workflow
- Encryption in transit and at rest
- Short-lived signed document URLs
- Restricted administrative document access
- Audit logging
- Rate limiting
- OTP abuse prevention
- Input validation
- Safe error responses
- Protection against SQL injection
- Protection against insecure direct object references
- Location privacy
- Data minimization
- Configurable data retention
- Account deletion workflow
- Secrets stored outside source code

Never expose Firebase service account keys, storage credentials, or database passwords in mobile applications.

Before real-world launch, review applicable Indian privacy, identity-verification, child-safety, and emergency-service requirements.

## 14. PROJECT FOLDER STRUCTURE

Use this monorepo layout:

```text
HelpX/
├── apps/
│   ├── citizen/
│   ├── volunteer/
│   └── admin/
├── packages/
│   ├── shared-ui/
│   ├── shared-types/
│   └── api-client/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── ai/
│   │   ├── notifications/
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   └── requirements.txt
├── infrastructure/
│   ├── compose.yaml
│   └── env.example
├── docs/
└── README.md
```

## 15. FUTURE HOSPITAL APPLICATION

Design the architecture to support a third mobile application for hospitals.

Future capabilities:

- Hospital registration and verification
- Authorized medical staff accounts
- Blood donor registration
- Verified blood group records
- Donor consent management
- Donor availability
- Location-based donor discovery
- Hospital donor requests
- Secure donor contact workflow
- Medical report verification
- Donor privacy controls
- Donation history

Medical professionals must confirm donor eligibility, blood compatibility, and required screening.

Do not use AI alone to determine transfusion compatibility or donor eligibility.

Do not implement clinical matching as part of the initial prototype unless separately specified.

## 16. WORKING PROTOTYPE ACCEPTANCE CRITERIA

The prototype must demonstrate this complete end-to-end workflow:

1. Citizen opens HelpX Citizen.
2. Citizen registers using phone OTP.
3. Citizen submits identity documents through a protected upload process.
4. Administrator reviews and approves verification.
5. Volunteer registers through HelpX Volunteer.
6. Volunteer completes the appropriate verification workflow.
7. Administrator or authorized institution reviewer approves the volunteer.
8. Volunteer configures skills and availability.
9. Citizen creates a help request.
10. AI analyzes the request and suggests a category.
11. Citizen confirms the request.
12. Backend saves the request.
13. Eligible nearby volunteers see it in their feed.
14. Volunteer expresses interest.
15. Citizen receives a notification.
16. Citizen confirms a volunteer.
17. Backend creates the assignment.
18. Assigned volunteer receives task details.
19. Volunteer marks work as finished.
20. Citizen confirms completion.
21. Backend calculates and awards points.
22. Volunteer sees updated points.
23. Both apps display accurate task history.
24. Admin dashboard reflects the updated state.

Also demonstrate a separate controlled SOS test:

1. Citizen opens SOS.
2. Official emergency call shortcut is immediately available.
3. Citizen creates a test SOS event.
4. Backend selects eligible enrolled adult test volunteers.
5. Push notifications are sent.
6. Volunteer receives and acknowledges the alert.
7. Backend records acknowledgment and notification status.
8. Admin can monitor the event.

## 17. TESTING REQUIREMENTS

Implement:

- Unit tests
- API integration tests
- Database tests
- Authentication tests
- Authorization tests
- Role-isolation tests
- Request lifecycle tests
- Concurrent assignment tests
- AI classification fallback tests
- Location privacy tests
- Notification tests
- Verification access tests
- Points anti-fraud tests
- SOS eligibility tests
- Minor volunteer restriction tests
- Basic mobile end-to-end tests

Use fictional accounts and documents for automated testing.

## 18. DEVELOPMENT INSTRUCTIONS

Build the project in logical stages:

Phase 1: Repository and environment setup.

Phase 2: FastAPI backend, PostgreSQL, migrations, and health endpoints.

Phase 3: Firebase authentication and role-based access.

Phase 4: Citizen and volunteer registration.

Phase 5: Secure identity-document upload and admin verification.

Phase 6: Citizen request creation and AI classification.

Phase 7: Volunteer location-based discovery and offers.

Phase 8: Assignment, task tracking, completion, and feedback.

Phase 9: Points and rewards.

Phase 10: Push notifications and controlled SOS functionality.

Phase 11: Safety reporting, admin moderation, and testing.

Phase 12: Android development builds and end-to-end demonstration.

For each phase:

- Generate actual source code.
- Explain where files belong.
- Provide required commands.
- Configure environment variables.
- Include database migrations.
- Include necessary API endpoints.
- Include relevant frontend screens.
- Add error handling.
- Add tests.
- Explain how to run and verify the feature.
- Clearly identify any external credentials or services required.

Do not replace required functionality with fake buttons, hardcoded success messages, or static sample data.

Mocks may be used only in clearly labeled test environments.

Do not claim a feature is functional until its dependencies are configured and the relevant workflow is tested.

If credentials, cloud services, or native build tools are unavailable, implement the corresponding integration boundary, document the exact configuration steps, and clearly report the feature as unverified rather than pretending it works.

## 19. FINAL DELIVERABLES

Produce:

1. Two separately installable Android applications.
2. Functional React admin dashboard.
3. FastAPI backend.
4. PostgreSQL database schema.
5. Alembic migrations.
6. AI text classification integration.
7. Location-based volunteer matching.
8. Identity verification workflow.
9. Push notification integration.
10. Controlled SOS alert system.
11. Task management and completion system.
12. Volunteer points and rewards.
13. Safety and dispute reporting.
14. API documentation.
15. Environment configuration examples.
16. Docker-based local setup.
17. Test suite.
18. README with complete installation instructions.
19. Architecture and database documentation.
20. Android build instructions.

## 20. IMPORTANT FINAL INSTRUCTION

Treat HelpX as a serious startup prototype, not a classroom CRUD application.

Prioritize correctness, security, usability, accessibility, and maintainability.

Build working vertical slices rather than generating hundreds of disconnected files.

Maintain consistent API contracts between mobile apps and backend.

Do not skip backend implementation, authentication, database persistence, or authorization.

Do not invent successful external integrations.

Start by generating the complete project architecture, dependency configuration, and runnable development environment. Then implement the first working vertical slice: authentication, role separation, and profile creation.

Continue incrementally until the defined prototype acceptance criteria are satisfied.

**Project name: HelpX**

**Project type: AI-powered community assistance and emergency volunteer coordination platform**

**Primary target: Android**

**Initial applications: Citizen App, Volunteer App, Admin Dashboard**

**Development goal: Fully functional, end-to-end working prototype with a clear path to secure real-world deployment.**