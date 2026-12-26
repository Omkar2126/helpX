# **HelpX — Project Summary**

Startup Prototype

AI-powered Mobile Platform

## **1. Project overview**

**Project Name:** HelpX

**Project Type:** Mobile Application / Social Impact Technology / Community Assistance Platform

**Core Idea:** HelpX is an AI-powered community assistance platform that connects people who need help with verified nearby volunteers who have the skills and ability to assist them.

The goal is to make asking for help easier, safer, and more accessible, particularly for elderly people, women, people with disabilities, and individuals who may struggle to find assistance.

## **2. Problem statement**

People often struggle to get assistance with everyday activities or unexpected situations because:

- They don't know whom to contact.
- They lack knowledge or ability to complete certain tasks.
- Elderly people may have difficulty performing daily activities.
- Women may feel unsafe when they need assistance, particularly at night.
- People in emergencies may not know how to find nearby support.
- Existing platforms don't necessarily connect people with verified, capable local volunteers.

**HelpX aims to bridge this gap through a trusted, technology-enabled volunteer network.**

## **3. Main objectives**

1. Make requesting help simple and accessible.
2. Connect citizens with suitable nearby volunteers.
3. Verify volunteers to build trust.
4. Use AI to understand and categorize assistance requests.
5. Provide emergency alert functionality.
6. Recognize volunteers through points and rewards.
7. Create a scalable community assistance ecosystem.

## **4. Application structure**

HelpX consists of three planned applications.

[Volunteer app concept by Sajan Shrestha on Dribbble](https://images.openai.com/static-rsc-4/DICCegWaX0XyMzMKJJwcnTB49NmlE-tikghxSJSVdTSQZhcaj0Qu7mRnpr4T_S8mV50KW6aiBASXYKRzvkC5_HRt2WIDcuqBosFo9E-9Etafc6Af7a6wyrybipn3KszkpqbRd1ArG07luvykinQxqiUTQ8f-AT-cmuWG1cIFr1w?purpose=inline)

**1. HelpX Citizen App**

For people requesting assistance.

- Phone OTP registration and identity verification.
- Create assistance requests.
- AI-based request categorization.
- SOS emergency button.
- Find and confirm volunteers.
- Track assistance and submit feedback.

[POINT — Winchester Rescue Mission](https://images.openai.com/static-rsc-4/UtTR77VTihgjoCOT5U7JbBd5CebZLTZvpxqe2_W3awYDBJbi8KpnOVoVOsW2wnmxdloFLY8FgV5pkyRQLa9AN8IB4KLX7zLrKB9hfDM3q0mrqxpnOUXvUsGrNZpOYEqWT3VNscJFRDBdG9sbYEUoaoLW0-5ecaC0nm-jITrhlhk?purpose=inline)

**2. HelpX Volunteer App**

For verified students and adults.

- Registration and verification.
- Skills and availability management.
- Nearby assistance requests.
- Accept or express interest in tasks.
- Manage active assistance.
- Earn points and achievements.

[WowDash – Multi-Framework Admin Dashboard Template (Tailwind, React, Bootstrap, Laravel, Django, Next.js) - Design Template Place](https://images.openai.com/static-rsc-4/590xpc4927L40K8_j2fE9QtwjiiKXBSeWLJgjp5sewYSZP5o-9SDpQEPCnT9Veu4MYlpbGqF9488oVK2SEkNJ-wAaP7qOmnLJG5fXesYzmKTUqWTPhybT5rVy38lsxZuW4ySsIQLt_vn1QstderCNMiOA5EAgUintfJmppHIo-s?purpose=inline)

**3. HelpX Admin Dashboard**

For platform administrators and authorized college reviewers.

- Verify citizens and volunteers.
- Manage requests.
- Monitor SOS events.
- Handle disputes and complaints.
- Manage qualifications and points.
- Monitor platform activity.

## **5. Key features**

| Feature               | Description                                   |
| --------------------- | --------------------------------------------- |
| Identity verification | Manual document verification                  |
| AI classification     | Understands requests and suggests categories  |
| Nearby matching       | Finds eligible volunteers based on location   |
| Skill matching        | Matches tasks with volunteer capabilities     |
| SOS                   | Emergency call shortcut and volunteer alerts  |
| Location privacy      | Approximate location before assignment        |
| Task tracking         | Tracks assistance from request to completion  |
| Points system         | Rewards completed volunteer activities        |
| Safety system         | Reporting, restrictions, and dispute handling |
| Notifications         | Real-time request and assignment updates      |

## **6. Assistance categories**

HelpX will support predefined categories, AI suggestions, and an Other category.

- Daily assistance
- Elderly assistance
- Educational support
- Digital literacy
- Grocery and household errands
- Accessibility assistance
- Navigation and travel guidance
- Safe accompaniment
- Specialized services
- Emergency assistance

Risky or regulated tasks require additional qualifications and safeguards.

## **7. Volunteer verification system**

Two types of volunteers are supported:

| Volunteer type    | Verification                                                |
| ----------------- | ----------------------------------------------------------- |
| Students aged 16+ | College verification and additional restrictions for minors |
| Adults aged 18+   | Manual identity verification                                |

Volunteers must be approved before accessing normal assistance requests.

Specialized services require verified qualifications.

## **8. AI integration**

AI is a central component of HelpX.

When a citizen describes a problem, AI analyzes the description and suggests:

- Request category
- Subcategory
- Urgency
- Required skills
- Risk indicators
- Suitable volunteer capabilities

The backend then filters and ranks eligible volunteers using distance, availability, qualifications, and other criteria.

AI assists decision-making; it does not independently authorize risky activities or replace emergency professionals.

## **9. Emergency SOS system**

The SOS feature will:

1. Allow citizens to access official emergency calling.
2. Capture an emergency description.
3. Obtain location with appropriate consent.
4. Identify eligible adult volunteers.
5. Send push notifications to enrolled volunteers.
6. Track acknowledgments and notification failures.
7. Escalate relevant incidents to administrators.

Volunteer alerts supplement official emergency services and are not a replacement for them.

## **10. Technology stack**

| Component           | Technology                                    |
| ------------------- | --------------------------------------------- |
| Mobile applications | React Native + Expo                           |
| Language            | TypeScript                                    |
| Admin dashboard     | React.js                                      |
| Backend             | Python + FastAPI                              |
| Database            | PostgreSQL + PostGIS                          |
| Authentication      | Firebase Authentication                       |
| Notifications       | Firebase Cloud Messaging / Expo Notifications |
| AI                  | LLM-based text classification                 |
| Database ORM        | SQLAlchemy                                    |
| Migrations          | Alembic                                       |
| State management    | Zustand / React Query                         |
| Infrastructure      | Docker                                        |
| Version control     | Git                                           |

## **11. Database modules**

The database will manage:

- Accounts and profiles
- Identity verification
- Institutions
- Volunteer skills and qualifications
- Assistance categories
- Help requests
- Request locations
- AI classifications
- Volunteer offers
- Assignments
- Task history
- Feedback
- Points and rewards
- Notifications               
- SOS events
- Safety reports
- Disputes
- Audit logs

## **12. Business model**

Initial phase: Free platform

The initial prototype will be free for citizens and volunteers.

Potential future revenue models:

- Institutional partnerships
- College and university partnerships
- CSR-funded community assistance
- NGO partnerships
- Sponsored community programs
- Optional institutional subscriptions

The primary objective initially is community impact and building trust, not monetization.

## **13. Development roadmap**

| Phase | Deliverable                              |
| ----- | ---------------------------------------- |
| 1     | Development environment and architecture |
| 2     | Authentication and profiles              |
| 3     | Identity verification                    |
| 4     | Citizen request management               |
| 5     | AI classification                        |
| 6     | Volunteer discovery and matching         |
| 7     | Task assignment and tracking             |
| 8     | Points and rewards                       |
| 9     | Notifications and SOS                    |
| 10    | Admin dashboard and testing              |

## **14. Future expansion**

[The Coordination Problem That Kills: Designing Blood Help, an Emergency Blood Donation App | by Tazegul Ovezova | Mar, 2026 | Medium]
**HelpX Hospital App**

A third application for verified hospitals to find potential blood donors based on blood group, availability, location, and verified medical eligibility.

Reach4Help | Unifying Help Worldwide

**Multi-city expansion**

Expand the verified volunteer network across cities, colleges, NGOs, and community organizations.

## **15. Initial launch strategy**

- **Launch area:** One city or local area.
- **Initial users:** Citizens, students, and verified adult volunteers.
- **Initial platforms:** Android.
- **Prototype priority:** Citizen and Volunteer applications.
- **Admin priority:** Verification and monitoring.
- **Hospital application:** Future development.

## **16. Project vision**

> HelpX — A little help can make a big difference.

HelpX aims to create a community where people don't have to struggle alone to get assistance.

By combining verified volunteers, AI-powered request understanding, location-based matching, and safety-focused technology, HelpX can make community assistance more accessible, organized, and trustworthy.

**One-line description:**

HelpX is an AI-powered community assistance and emergency volunteer coordination platform that connects people in need with verified, skilled, and nearby volunteers through intelligent request classification and location-based matching.