# MyAjo Frontend

The **MyAjo Frontend** is a modern Single Page Application (SPA) built with React 19, TypeScript, and Vite. It interfaces with the MyAjo REST API to provide members with real-time visibility into savings group status, contribution ledgers, payout schedules, and peer-to-peer slot swap proposals.

---

## 1. Technology Stack

- **Framework:** React 19
- **Build Tool:** [Vite](https://vitejs.dev/) with Fast Refresh / HMR
- **Language:** TypeScript 5.8 (Strict type checking enabled)
- **Styling:** Modular Vanilla CSS & Flexbox/Grid
- **Linting:** ESLint 9 with typescript-eslint

---

## 2. Directory Structure

```
frontend/
├── public/                      # Static assets and SVG icons
│   ├── favicon.svg
│   └── icons.svg
├── src/
│   ├── assets/                  # Hero illustrations and framework logos
│   │   ├── hero.png
│   │   ├── react.svg
│   │   └── vite.svg
│   ├── types/
│   │   └── index.ts             # Strict TypeScript domain interfaces & enum unions
│   ├── App.css                  # Core component styles
│   ├── App.tsx                  # Root application view
│   ├── index.css                # Global variables, typography, and layout reset
│   └── main.tsx                 # React DOM mount point
├── Dockerfile                   # Node 20-alpine container definition
├── index.html                   # HTML document template
├── package.json                 # Scripts and dependencies
├── tsconfig.json                # Project-wide TypeScript configuration
├── tsconfig.app.json            # App-level TypeScript compilation flags
└── vite.config.ts               # Vite bundler configuration & server host options
```

---

## 3. Getting Started & Development

### Running with Docker Compose (Recommended)
From the project root:
```bash
docker compose up frontend
```
The application will be served at `http://localhost:5173`.

### Running Locally with Node.js
Ensure Node.js 20+ and npm are installed:
```bash
# 1. Navigate to frontend directory
cd frontend

# 2. Install dependencies
npm install

# 3. Start local development server with HMR
npm run dev

# 4. Run production build
npm run build

# 5. Run ESLint checks
npm run lint
```

Environment variables are passed to the frontend via `VITE_API_URL` (default: `http://localhost:8000`).

---

## 4. Domain Types & Strict Type-Safety

All domain models in `src/types/index.ts` strictly mirror backend entities and enums. Each enum is modeled as both a TypeScript string union type and a companion runtime `const` object:

```typescript
// Cycle Frequency
export type CycleFrequency = "weekly" | "monthly";
export const CycleFrequency = {
  WEEKLY: "weekly",
  MONTHLY: "monthly",
} as const;

// Group Status
export type GroupStatus = "pending" | "active" | "completed";
export const GroupStatus = {
  PENDING: "pending",
  ACTIVE: "active",
  COMPLETED: "completed",
} as const;

// Member Roles
export type MemberRole = "admin" | "member";
export const MemberRole = {
  ADMIN: "admin",
  MEMBER: "member",
} as const;

// Transaction Status
export type TransactionStatus = "pending" | "verified" | "rejected" | "completed";
export const TransactionStatus = {
  PENDING: "pending",
  VERIFIED: "verified",
  REJECTED: "rejected",
  COMPLETED: "completed",
} as const;

// Swap Status
export type SwapStatus = "pending" | "approved" | "rejected" | "expired";
export const SwapStatus = {
  PENDING: "pending",
  APPROVED: "approved",
  REJECTED: "rejected",
  EXPIRED: "expired",
} as const;
```

### Separated User Identity
In adherence to FinTech domain rules, user identity always separates names:
```typescript
export interface User {
  id: string;
  email: string;
  username: string;
  first_name: string;
  last_name: string;
  other_names: string | null;
  is_active: boolean;
  created_at: string;
}
```
Never concatenate names into a single `full_name` payload when submitting to or reading from API endpoints.

---

## 5. Integration Guides for ROSCA Workflows

### 5.1 Rendering Group Contribution Transparency Ledgers
**Endpoint:** `GET /api/v1/groups/{group_id}/contributions?cycle_number={n}`

The transparency ledger allows every member of a savings group to confirm that peers have fulfilled their financial obligations before payouts are disbursed:
- **Reference Masking:** If the authenticated user is a regular `MEMBER`, `payment_reference` will be masked (e.g., `***9812`). Only users with `role: "admin"` receive the unmasked reference. Render masked references in monospace font to signify privacy protection.
- **Status Badges:** Map `status` to distinct UI states:
  - `pending`: Yellow / Warning badge ("Awaiting Admin Verification")
  - `verified`: Green / Success badge ("Contribution Verified")
  - `rejected`: Red / Danger badge ("Payment Rejected")
- **Cycle Filtering:** Provide cycle tabs ($1 \dots \text{total\_slots}$) to allow filtering ledger rows per round.

### 5.2 Displaying Pooled Pot Payouts
**Endpoint:** `GET /api/v1/groups/{group_id}/payouts`

Payout records reflect the disbursement of the pooled total to the designated recipient for each round:
- **Recipients:** Match `membership_id` against the group's `members` array to render the recipient member's name and slot number.
- **Disbursement Requirement:** In UI views where admins trigger payouts (`POST /api/v1/groups/{group_id}/payouts`), disable the trigger button until every active group member's contribution row for that cycle displays `status === "verified"`.

### 5.3 Managing Peer Slot-Swap Proposals
**Endpoints:**
- `GET /api/v1/groups/{group_id}/swaps` (Transparency list)
- `POST /api/v1/groups/{group_id}/swaps` (Initiate proposal)
- `POST /api/v1/groups/{group_id}/swaps/{swap_id}/respond` (Accept / Reject)

The slot swap feature empowers members to negotiate payout orders without administrative intervention:
- **Public Visibility:** Render all swaps in the group view so members understand why rotation orders changed.
- **Action Buttons for Recipient:** When `current_user.id === swap.receiver.user_id` and `swap.status === "pending"`, display "Accept" and "Decline" actions.
- **Post-Swap UI Refresh:** Upon receiving an `approved` response, trigger a re-fetch of group details (`GET /api/v1/groups/{group_id}`) because the backend's atomic sentinel swap will have swapped the `payout_order` values of both members.
