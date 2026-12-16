# Master Module — UI Behavior, User Expectations & Data Flow Specification

This document describes the complete behavior, button interactions, user expectations, role-based access rules (RBAC), and end-to-end data flow of the **Master** module in the AutoRiders Admin Portal.

It is structured around the **new UI arrangement** where **Master** is selected from the top-left **Your Apps** switcher and exposes four horizontal sub-tabs directly in the header:

1. **Driver** (`/drivers`)
2. **Admins** (`/admins`)
3. **Ride Category** (`/categories/rides`)
4. **Branch Category** (`/categories/branches`)

> **Note:** In the legacy header layout, these lived under separate `Masters` (`Drivers`, `Admins`) and `Category` (`Ride Category`, `Branch Category`) dropdowns. The new UI unifies them under the **Master** app bar while preserving the exact same underlying behavior, permissions, and API flows.

---

## 1. Global Header & Sub-Tab Navigation Behavior

### 1.1 App Switcher (`Your Apps`)
* **Trigger:** Grid icon button at the top-left of the header.
* **Behavior:** Opens a popover listing the portal apps (`Dashboard`, `Duties`, `Live`, `Chauffeur Management`, `Payroll`, `Master`).
* **Active State:** When on any Master route (`/drivers`, `/admins`, `/categories/rides`, `/categories/branches`), **Master** is highlighted in the switcher and shown as an active pill next to the **AUTORIDERS** brand logo.

### 1.2 Master Sub-Tabs Visibility (RBAC)
| Sub-Tab | Route | Who Can See It |
| :--- | :--- | :--- |
| **Driver** | `/drivers` | `super_admin`, or users with `can_view_drivers` or `can_edit_drivers` |
| **Admins** | `/admins` | `super_admin`, or users with `can_manage_admins` |
| **Ride Category** | `/categories/rides` | `super_admin`, or users with `can_view_categories` or `can_edit_categories` |
| **Branch Category** | `/categories/branches` | `super_admin`, `admin`, `operator` with category view/edit permissions. **Hidden** for branch-scoped roles (`branch_admin`, `branch_operator`); direct navigation to `/categories/branches` redirects to `/categories/rides`. |

### 1.3 Right-Side Header Controls
* **User Badge (`email` + `role`):** Displays the logged-in user's email/username and role label (e.g., `admin@autoriders.in` / `Super Admin`). Clicking it opens the user's own profile/password controls.
* **Logout Button:** Clears the auth session/token and redirects to `/login`.
* **First-Login Guard:** If `user.must_change_password` is `true`, the entire layout is blocked by `ChangePasswordModal` until the password is updated.

---

## 2. Sub-Tab 1: `Driver` (`DriversRegistry`)

**Route:** `/drivers`  
**Purpose:** Central registry for onboarding drivers, viewing/editing their profiles, assigning them to a Branch and Ride Category, resetting mobile app passwords, and activating/deactivating accounts.

### 2.1 Top Header Bar Buttons
| Button | Visibility / State | Expected Behavior |
| :--- | :--- | :--- |
| **Export** | Visible only if `can(user, 'export', 'drivers')` (requires `can_export` **AND** view/edit drivers). Disabled while `loading` or `isExporting`. | Calls `GET /v1/admin/drivers/export` with active filters (`search`, `branch_id`, `is_active`) as `blob`. Downloads `drivers_YYYY-MM-DD.csv` and shows a success toast. |
| **Refresh** (`refresh` icon) | Always visible; icon spins while `loading`. | Re-fetches `GET /v1/admin/drivers` using current `page`, `pageSize`, `search`, `filterStatus`, and `selectedBranchId`. |
| **+ Add Driver** (Red button) | Visible only if `can(user, 'create', 'drivers')` (`can_edit_drivers`). | Opens `AddDriverModal` to register a new driver. |

### 2.2 Filter & Search Bar
1. **Search Input (`Search driver name, mobile, DL number...`)**
   * Pressing **Enter** resets `page` to `1` and queries the backend with `search`.
   * Clicking the **Clear (`×`)** button (visible when text is entered) clears `search` and resets `page` to `1`.
2. **Status Filter Dropdown**
   * Options: `Active Drivers` (default, `is_active=true`), `Inactive Drivers` (`is_active=false`), `All Drivers` (no `is_active` param).
   * Changing the value resets `page` to `1` and immediately re-fetches drivers.
3. **Branch Filter Dropdown**
   * Nationwide users (`allowedBranchIds === null`) see `All branches (Nationwide)` plus all branches.
   * Multi-branch users see only their `effectiveBranches`.
   * **Single-Branch Lock:** If the user is locked to exactly 1 branch, the dropdown is disabled with a `lock` icon and pinned to that branch.
   * Changing the branch resets `page` to `1` and re-fetches drivers.

### 2.3 Drivers Table & Row Interactions
* **Columns:** `DRIVER` (Name + `ID #`), `MOBILE`, `BRANCH`, `CATEGORY`, `TIMINGS & WORKING HOURS` (shows `reporting_from – reporting_to`, a `lock Category` badge indicating timings are inherited from the Ride Category as Single Source of Truth, and `working_hours_display`), `STATUS` (`Active` / `Inactive` pill), `ACTIONS` (sticky right column).
* **Row Click:** Clicking anywhere on a row (except inside `ACTIONS`) opens `DriverProfileModal` in **View Mode** (`initialEditMode = false`).
* **Empty State:** Displays `No drivers found` / `No driver records matching your filters.` when 0 rows match.
* **Error State:** Displays an inline rose alert banner with a **Retry** button that calls `fetchDrivers()`.

### 2.4 Row Action Buttons (`ACTIONS` Column)
All three row actions are visible only if `can(user, 'edit', 'drivers')` (`can_edit_drivers`):

| Button | Expected Behavior |
| :--- | :--- |
| **Edit** (`edit_calendar` icon) | Opens `DriverProfileModal` directly in **Edit Mode** (`initialEditMode = true`). |
| **Reset Password** (`lock_reset` icon) | Prompts `window.confirm(...)` warning that existing active sessions will be terminated. On confirm, calls `POST /v1/admin/drivers/{id}/reset-password`, resets password to `driver@autoriders`, and displays the temporary password in a toast. |
| **Deactivate / Activate** | Prompts `window.confirm(...)`. On deactivation, warns that the driver's active mobile session will be terminated. Calls `POST /v1/admin/drivers/{id}/deactivate` or `/activate`, then refreshes the list. |

### 2.5 Pagination Footer (`TablePagination`)
* Displays `Showing X to Y of Z drivers`, a `Rows` page-size selector (`25` default), and `< Previous` / `Page A of B` / `Next >` controls.

### 2.6 Driver Modals & Data Flow

#### `AddDriverModal`
* **Inputs:**
  * **Driver Name** (required)
  * **Mobile Number** (required, validated against `/^[6-9]\d{9}$/`)
  * **Operating Branch / Depot** (required; defaults to first available branch)
  * **Default Ride Category** (dynamically loaded via `GET /v1/categories?branch_id={branchId}` whenever branch changes)
  * **Default Duty Hours** (auto-synced and read-only/derived from the selected Ride Category's `working_hours_display` or `reporting_from`/`reporting_to`)
  * **Active Toggle** (`isActive`, default `true`)
* **Submission Flow:**
  1. Validates name, 10-digit mobile, and branch.
  2. Sends `POST /v1/admin/drivers` with `{ name, mobile, branch_id, ride_category_id, default_category, is_active }`.
  3. On success: shows toast with initial password `driver@autoriders`, triggers `onSuccess()` to refresh the table, and closes modal.
  4. On duplicate/name-collision error: displays backend error and clickable suggested full names if returned.
  5. **Esc** key closes the modal.

#### `DriverProfileModal`
* **On Open:** Fetches `GET /v1/admin/drivers/{id}` (full profile + `recent_shifts`) and active categories for the driver's branch.
* **View Mode:** Shows driver identity, mobile, branch, category, locked category timings, DL number, DL expiry, DOB, and recent shift history.
* **Edit Mode:** Allows updating `name` (uppercased on save), `mobile`, `branch_id`, `default_category` / `ride_category_id` (auto-syncing duty hours), `dl_number`, `dl_expiry`, and `dob` via `PATCH /v1/admin/drivers/{id}`.
* **Password Reset Inside Modal:** Calls `POST /v1/admin/drivers/{id}/reset-password` and shows the temporary password with a one-click Copy button.

---

## 3. Sub-Tab 2: `Admins` (`AdminsRegistry`)

**Route:** `/admins`  
**Purpose:** Manage portal administrators and operators, their role hierarchy, branch/category scopes, granular permissions, and Super Admin ownership transfer.

### 3.1 Top Header Bar Buttons
| Button | Visibility / State | Expected Behavior |
| :--- | :--- | :--- |
| **Export** | Visible only if `can(user, 'export', 'admins')`. Disabled while `loading` or `isExporting`. | Calls `GET /v1/admin/admins/export` with active filters and downloads `admins_YYYY-MM-DD.csv`. |
| **Refresh** (`refresh` icon) | Always visible; spins while `loading`. | Re-fetches `GET /v1/admin/admins` with current filters. |
| **Transfer Ownership** (`vpn_key` icon) | Visible **only** to `super_admin`. | Opens `TransferOwnershipModal`. |
| **+ Add Admin** (Red button) | Visible only if `can(user, 'create', 'admins')`. | Opens `AddAdminModal`. |

### 3.2 Filter & Search Bar
1. **Search Input (`Search admin name, email, mobile...`):** Submits on **Enter**; clear (`×`) resets search.
2. **Status Filter Dropdown:** `Active Admins (count)`, `Inactive Admins (count)`, `All Admins (count)`. Resets `page` to `1` and re-fetches.
3. **Branch / Depot Filter Dropdown:** Shows `All Depots (N)` (unless single-branch locked) and `effectiveBranches`. Single-branch scoped users see a locked dropdown (`lock` icon).

### 3.3 Admins Table & Row Interactions
* **Columns:** `ADMIN` (Name + `You` badge if current user + `ID #`), `OFFICIAL EMAIL`, `MOBILE`, `BRANCH / DEPOT` (`All Branches (HQ)` for nationwide/super_admin, or branch list with `N branches` badge), `ROLE` (color-coded pill: `Super Admin`, `Admin`, `Operator`, `Branch Admin`, `Branch Operator`), `STATUS` (`Active` / `Inactive`), `ACTIONS` (sticky right).
* **Row Click:** Opens `AdminProfileModal` in View Mode.
* **Client-Side Pagination:** Slices the fetched `admins` array by `page` and `pageSize` (default `25`).

### 3.4 Row Action Buttons (`ACTIONS` Column)
| Button | Visibility / Guard | Expected Behavior |
| :--- | :--- | :--- |
| **Transfer Ownership** (`vpn_key`) | Shown only when logged-in user is `super_admin` and row is `super_admin`. | Opens `TransferOwnershipModal`. |
| **Edit** (`edit_calendar`) | Shown if `can(user, 'edit', 'admins')` and row is **not** the current user. | Opens `AdminProfileModal` in Edit Mode. |
| **Deactivate / Activate** | Shown if `can(user, 'deactivate', 'admins')`. Disabled if target is the current user (`You`) or an active `super_admin`. | Calls `POST /v1/admin/admins/{id}/deactivate` or `/activate`, shows toast, and refreshes list. |

### 3.5 Admin Modals & Data Flow

#### `AddAdminModal`
* **Role Hierarchy (`getAllowedCreationRoles`):**
  * `super_admin` can create: `super_admin` (Transfer Ownership), `admin`, `operator`, `branch_admin`, `branch_operator`.
  * `admin` (with `can_manage_admins`) can create: `admin`, `operator`, `branch_admin`, `branch_operator`.
  * `branch_admin` can create: `branch_operator`, `operator` (within their branch scope).
  * `operator` / `branch_operator` (with permission) can create: `operator`, `branch_operator`.
* **Validation Rules:**
  * **Name** required.
  * **Mobile** optional, if provided must be 10 digits.
  * **Official Email** required; mobile-number logins are rejected; domain must end with `@autorider.in`, `@autoriders.in`, or `@rentcarindia.com`.
  * **Password** defaults to `admin@autoriders`, minimum 8 characters.
  * **Branch Assignment:** Mandatory (at least 1 branch) for `branch_admin`, `branch_operator`, or any branch-scoped creator.
* **Permission Coupling:**
  * Creator can only grant permissions they themselves possess (`canGrantPermission`).
  * Checking any `Edit` permission (`can_edit_drivers`, `can_edit_shifts`, `can_edit_attendance`, `can_edit_categories`) automatically checks its matching `View` permission.
  * Unchecking a `View` permission automatically unchecks its matching `Edit` permission.
* **Submission:** `POST /v1/admin/admins`. If `role === 'super_admin'`, triggers an ownership-transfer confirmation dialog first and refreshes the current user's auth state afterward.

#### `AdminProfileModal`
* Fetches `GET /v1/admin/admins/{id}` (details + `recent_logs` audit trail).
* Supports viewing/editing role, branch scope, category scope, and permissions, resetting another admin's password, or changing own password via `ChangePasswordModal`.

#### `TransferOwnershipModal`
* **Step 1 (`form`):** Collects New Super Admin Email ID (corporate domain required, must differ from current Super Admin email), Optional Full Name, and Optional New Password (min 8 chars).
* **Step 2 (`confirm`):** Confirmation step before executing `POST /v1/admin/admins/transfer-ownership`, then calls `refreshUser()` and reloads the admins list.

---

## 4. Sub-Tab 3: `Ride Category` (`CategoriesManager` — `/categories/rides`)

**Route:** `/categories/rides`  
**Purpose:** Define shift templates (**Corporate** and **STR**) per branch, including reporting times, working hours, and meal/duty allowances. **Ride Categories act as the Single Source of Truth for driver shift timings.**

### 4.1 Top Header Bar Buttons
| Button | Visibility / State | Expected Behavior |
| :--- | :--- | :--- |
| **Export** | Visible if `can(user, 'export', 'categories')`. | Generates a client-side CSV (`ride_categories_YYYY-MM-DD.csv`) from `filteredRides` with columns: `Category ID, Category Name, Type, Branch, Reporting, Working Hours, Allowances, Status`. |
| **Refresh** (`refresh` icon) | Always visible; spins while `loading`. | Re-fetches `GET /v1/admin/branches` and `GET /v1/admin/categories`, then shows `Refreshed` info toast. |
| **+ Add Category** (Red button) | Visible only if `can(user, 'edit', 'categories')` (`canEditCategories`). | Opens the 2-step **Add Ride Category** modal. |

### 4.2 Filter & Search Bar
1. **Search Input (`Search ride categories...`):** Filters client-side across category `name`, `branch_name`, and `type`; resets `page` to `1`. Clear (`×`) resets search.
2. **Status Filter Dropdown:** `All Statuses (count)`, `Active Only`, `Inactive Only`. Resets `page` to `1`.
3. **Branch Scoping:** Automatically filters out categories belonging to branches outside `allowedBranchIds` for scoped users.

### 4.3 Ride Categories Table
* **Columns:** `#` (row index), `CATEGORY NAME`, `TYPE` (`Corporate` purple badge / `STR` blue badge), `BRANCH`, `REPORTING` (`HH:MM – HH:MM` or `—` for Corporate), `WORKING HOURS` (e.g. `9 h 30 m`), `ALLOWANCES` (pills showing `Name ₹Amount`), `STATUS` (`Active` / `Inactive`), `ACTIONS` (sticky right).

### 4.4 Row Action Buttons (`ACTIONS` Column)
| Button | Expected Behavior |
| :--- | :--- |
| **Edit** | Opens the **Edit Ride Category** modal pre-filled with the category's type rules, timings, working hours, and allowances. Saves via `PUT /v1/admin/categories/{id}`. |
| **Deactivate / Activate** | When deactivating an active category, displays `window.confirm(...)` warning: *"Deactivating this category will automatically deactivate all drivers assigned to it and revoke their mobile app sessions."* Calls `PUT /v1/admin/categories/{id}` with `{ is_active: nextStatus }` and reloads data. |

### 4.5 Add Ride Category 2-Step Modal Flow
1. **Card 1 — Choose Category Type:**
   * **Corporate (`Fixed Shift`):** Only total working hours are entered; reporting from/to timings are disabled (`null`). Default name: `Corporate`.
   * **STR (`Short Term Rental`, `STR- Prefix Locked`):** Custom client shift. Requires client name (stored as `STR- {client}`), `Reporting From` (default `09:00`), and `Working Hours` (default `9.5`).
   * **Continue** button advances to Card 2; **Cancel** closes the modal.
2. **Card 2 — Configure Shift Rules & Allowances:**
   * **Branch Selection:** Chooses from available branches.
   * **Working Hours & Auto-Calculation:** Accepts decimal (`9.5`), `H:MM`, or `X h Y m` formats via `parseWorkingHoursToMinutes`. For `STR`, `Reporting To` is automatically calculated as `(startMin + dutyMin) % 1440` (handles 24-hour cycles and overnight wraps).
   * **Allowances Builder:** Add/remove dynamic allowance rows (`name`, `fromTime`, `toTime`, `amount` in ₹). Blank-named rows are filtered out on submit.
   * **Submit:** Calls `POST /v1/admin/categories`, prepends the new category, shows toast, and reloads data.

---

## 5. Sub-Tab 4: `Branch Category` (`CategoriesManager` — `/categories/branches`)

**Route:** `/categories/branches`  
**Purpose:** Manage operating branches / depots nationwide.  
**Access:** Restricted to nationwide roles (`super_admin`, `admin`, `operator` with category permissions). Branch-scoped roles (`branch_admin`, `branch_operator`) are automatically redirected to `/categories/rides`.

### 5.1 Top Header Bar Buttons
| Button | Visibility / State | Expected Behavior |
| :--- | :--- | :--- |
| **Export** | Visible if `can(user, 'export', 'categories')`. | Generates a client-side CSV (`branches_YYYY-MM-DD.csv`) from `filteredBranches` with columns: `Branch ID, Branch Name, Status`. |
| **Refresh** (`refresh` icon) | Always visible; spins while `loading`. | Re-fetches branches and categories, shows `Refreshed` info toast. |
| **+ Add Branch** (Red button) | Visible only if `can(user, 'edit', 'categories')`. | Opens the **Add Branch** modal. |

### 5.2 Filter & Search Bar
1. **Search Input (`Search branch depots...`):** Filters `branches` client-side by `name`; resets `page` to `1`.
2. **Status Filter Dropdown:** `All Statuses (count)`, `Active Only`, `Inactive Only`.

### 5.3 Branches Table & Actions
* **Columns:** `#`, `BRANCH NAME`, `STATUS` (`Active` / `Inactive`), `ACTIONS`.
* **Deactivate / Activate Button:**
  * When deactivating an active branch, prompts `window.confirm(...)` warning: *"Deactivating this branch will automatically deactivate all ride categories and drivers assigned to it, and revoke their mobile app sessions."*
  * Calls `PUT /v1/admin/branches/{id}` with `{ is_active: nextStatus }`, shows toast, and reloads data.
* **Add Branch Modal:**
  * Accepts a branch name, trims and converts it to **UPPERCASE**, and submits `POST /v1/admin/branches`.

---

## 6. End-to-End Data Flow & Entity Dependencies

```text
Branch Category (Branches / Depots)
  │
  ├──► Ride Category (Corporate / STR shift rules, timings, allowances per Branch)
  │       │
  │       └──► Driver (Assigned to Branch + Ride Category; inherits timings & working hours)
  │
  └──► Admins (Scoped to 1 or more Branches, optional Category scope, and granular RBAC permissions)
```

### Key Behavioral Rules Across All Master Sub-Tabs
1. **Cascading Deactivation:**
   * Deactivating a **Branch** deactivates all its **Ride Categories** and **Drivers** and revokes driver mobile sessions.
   * Deactivating a **Ride Category** deactivates all **Drivers** assigned to it and revokes their mobile sessions.
   * Deactivating a **Driver** terminates their active mobile session.
2. **Single Source of Truth for Shift Timings:**
   * Drivers do not store independent shift start/end times in the Master UI; selecting a **Ride Category** in `AddDriverModal` or `DriverProfileModal` automatically binds and displays that category's `working_hours_display` and `reporting_from – reporting_to`.
3. **Export Permission Rule:**
   * Exporting in `Driver` and `Admins` hits backend CSV endpoints (`/v1/admin/drivers/export`, `/v1/admin/admins/export`) and requires **both** `can_export` and view access to that resource.
   * Exporting in `Ride Category` and `Branch Category` generates CSVs client-side from the currently filtered list and requires `can_export` + category view access.
4. **Pagination Consistency:**
   * Changing any filter (`search`, `status`, `branch`) or `pageSize` resets `page` back to `1` across all four sub-tabs.
