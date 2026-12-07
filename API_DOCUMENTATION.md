# Blood Donation Management System - API Documentation

## Base URL
```
http://127.0.0.1:9090
```

## Authentication

### Login Endpoint
**Endpoint:** `POST /auth/login`  
**Description:** Login to get JWT token for authenticated requests.

**Headers:**
```
Content-Type: application/json
```

**Body:**
```json
{
  "email": "admin@blooddonation.com",
  "password": "admin123"
}
```

**Response:**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "id": 1,
    "name": "System Admin",
    "email": "admin@blooddonation.com",
    "role": "admin"
  }
}
```

**Example Request:**
```bash
POST http://127.0.0.1:9090/auth/login
Content-Type: application/json

{
  "email": "admin@blooddonation.com",
  "password": "admin123"
}
```

---

### Using Authentication Token
All admin endpoints require Bearer token authentication. Include the token in the Authorization header:
```
Authorization: Bearer <your_jwt_token>
```

---

## Feature 1: Admin User Role Management

### 1. Get All Users
**Endpoint:** `GET /admin/users/`  
**Description:** Get all users with optional filters for role, active status, and approval status.

**Headers:**
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Query Parameters:**
- `skip` (optional, default: 0): Number of records to skip
- `limit` (optional, default: 100): Maximum number of records to return
- `role` (optional): Filter by role (admin, donor, recipient)
- `is_active` (optional): Filter by active status (true/false)
- `is_approved` (optional): Filter by approval status (true/false)

**Response:** List of User objects

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/users/?role=donor&is_active=true&skip=0&limit=10
```

**Example Response:**
```json
[
  {
    "id": 1,
    "name": "John Doe",
    "email": "john@example.com",
    "phone": "+1234567890",
    "location": "New York",
    "blood_group": "O+",
    "role": "donor",
    "is_active": true,
    "is_approved": true,
    "created_at": "2024-01-01T00:00:00"
  }
]
```

---

### 2. Get User by ID
**Endpoint:** `GET /admin/users/{user_id}`  
**Description:** Get a specific user by their ID.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `user_id` (required): User ID

**Response:** User object

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/users/1
```

---

### 3. Update User Role and Permissions
**Endpoint:** `PUT /admin/users/{user_id}/role`  
**Description:** Update user role, activate/deactivate users, and approve users.

**Headers:**
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Path Parameters:**
- `user_id` (required): User ID

**Body:**
```json
{
  "role": "admin",  // optional: "admin", "donor", "recipient"
  "is_active": true,  // optional: true/false
  "is_approved": true  // optional: true/false
}
```

**Example Request:**
```bash
PUT http://127.0.0.1:9090/admin/users/2/role
Content-Type: application/json

{
  "role": "admin",
  "is_active": true
}
```

---

### 4. Approve Donor Registration
**Endpoint:** `POST /admin/users/{user_id}/approve-donor`  
**Description:** Approve a new donor registration. This approves both the user account and creates/updates the donor profile.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `user_id` (required): User ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/users/3/approve-donor
```

---

### 5. Deactivate User
**Endpoint:** `POST /admin/users/{user_id}/deactivate`  
**Description:** Deactivate an inactive user account.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `user_id` (required): User ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/users/4/deactivate
```

---

### 6. Activate User
**Endpoint:** `POST /admin/users/{user_id}/activate`  
**Description:** Activate a user account.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `user_id` (required): User ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/users/4/activate
```

---

### 7. Assign Admin Privileges
**Endpoint:** `POST /admin/users/{user_id}/assign-admin`  
**Description:** Assign admin privileges to a user.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `user_id` (required): User ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/users/5/assign-admin
```

---

## Feature 2: Admin Donor Registration and Blood Request Management

### 8. Get Pending Donor Registrations
**Endpoint:** `GET /admin/donors/pending`  
**Description:** View all pending donor registrations that need admin approval.

**Headers:**
```
Authorization: Bearer <token>
```

**Query Parameters:**
- `skip` (optional, default: 0): Number of records to skip
- `limit` (optional, default: 100): Maximum number of records to return

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/donors/pending?skip=0&limit=10
```

**Example Response:**
```json
[
  {
    "id": 1,
    "user_id": 3,
    "availability_status": "available",
    "last_donation_date": null,
    "total_donations": 0,
    "is_approved": false,
    "created_at": "2024-01-01T00:00:00",
    "user": {
      "id": 3,
      "name": "Jane Doe",
      "email": "jane@example.com",
      "blood_group": "A+",
      "role": "donor",
      "is_active": true,
      "is_approved": false
    }
  }
]
```

---

### 9. Get All Donors
**Endpoint:** `GET /admin/donors/all`  
**Description:** View all donor registrations with optional filters.

**Headers:**
```
Authorization: Bearer <token>
```

**Query Parameters:**
- `skip` (optional, default: 0)
- `limit` (optional, default: 100)
- `is_approved` (optional): Filter by approval status
- `availability_status` (optional): Filter by status (available, unavailable, donated_recently)

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/donors/all?is_approved=true&availability_status=available
```

---

### 10. Get Donor by ID
**Endpoint:** `GET /admin/donors/{donor_id}`  
**Description:** View a specific donor registration by ID.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `donor_id` (required): Donor ID

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/donors/1
```

---

### 11. Approve Donor Registration
**Endpoint:** `POST /admin/donors/{donor_id}/approve`  
**Description:** Approve a donor registration.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `donor_id` (required): Donor ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/donors/1/approve
```

---

### 12. Reject Donor Registration
**Endpoint:** `POST /admin/donors/{donor_id}/reject`  
**Description:** Reject a donor registration.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `donor_id` (required): Donor ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/donors/1/reject
```

---

### 13. Get All Blood Requests
**Endpoint:** `GET /admin/blood-requests`  
**Description:** View all blood requests with optional filters.

**Headers:**
```
Authorization: Bearer <token>
```

**Query Parameters:**
- `skip` (optional, default: 0)
- `limit` (optional, default: 100)
- `status` (optional): Filter by status (pending, approved, rejected, fulfilled, cancelled)
- `blood_group` (optional): Filter by blood group

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/blood-requests?status=pending&blood_group=O+
```

**Example Response:**
```json
[
  {
    "id": 1,
    "requester_id": 2,
    "blood_group": "O+",
    "quantity": 2.0,
    "hospital_name": "City Hospital",
    "urgency_level": "high",
    "location": "New York",
    "notes": "Urgent need",
    "status": "pending",
    "created_at": "2024-01-01T00:00:00",
    "requester": {
      "id": 2,
      "name": "Recipient Name",
      "email": "recipient@example.com"
    }
  }
]
```

---

### 14. Get Blood Request by ID
**Endpoint:** `GET /admin/blood-requests/{request_id}`  
**Description:** View a specific blood request by ID.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `request_id` (required): Blood Request ID

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/blood-requests/1
```

---

### 15. Approve Blood Request
**Endpoint:** `POST /admin/blood-requests/{request_id}/approve`  
**Description:** Approve a blood request.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `request_id` (required): Blood Request ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/blood-requests/1/approve
```

---

### 16. Reject Blood Request
**Endpoint:** `POST /admin/blood-requests/{request_id}/reject`  
**Description:** Reject a blood request.

**Headers:**
```
Authorization: Bearer <token>
```

**Path Parameters:**
- `request_id` (required): Blood Request ID

**Example Request:**
```bash
POST http://127.0.0.1:9090/admin/blood-requests/1/reject
```

---

### 17. Update Blood Request Status
**Endpoint:** `PUT /admin/blood-requests/{request_id}/status`  
**Description:** Update blood request status (approve, reject, mark as fulfilled, etc.).

**Headers:**
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Path Parameters:**
- `request_id` (required): Blood Request ID

**Body:**
```json
{
  "status": "approved"  // "pending", "approved", "rejected", "fulfilled", "cancelled"
}
```

**Example Request:**
```bash
PUT http://127.0.0.1:9090/admin/blood-requests/1/status
Content-Type: application/json

{
  "status": "fulfilled"
}
```

---

### 18. Get System Activity
**Endpoint:** `GET /admin/system-activity`  
**Description:** Monitor system activity including donor availability and number of active requests. Provides comprehensive analytics for admin dashboard.

**Headers:**
```
Authorization: Bearer <token>
```

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/system-activity
```

**Example Response:**
```json
{
  "total_users": 150,
  "total_donors": 80,
  "approved_donors": 75,
  "pending_donor_registrations": 5,
  "total_blood_requests": 200,
  "pending_requests": 15,
  "approved_requests": 150,
  "fulfilled_requests": 30,
  "available_donors_by_blood_group": {
    "O+": 20,
    "O-": 5,
    "A+": 15,
    "A-": 4,
    "B+": 12,
    "B-": 3,
    "AB+": 8,
    "AB-": 2
  },
  "active_donors_count": 69
}
```

---

### 19. Get Donor Availability Statistics
**Endpoint:** `GET /admin/donors/availability`  
**Description:** Get detailed donor availability statistics.

**Headers:**
```
Authorization: Bearer <token>
```

**Example Request:**
```bash
GET http://127.0.0.1:9090/admin/donors/availability
```

**Example Response:**
```json
{
  "available": 69,
  "unavailable": 5,
  "donated_recently": 6,
  "total": 80
}
```

---

## Error Responses

All endpoints may return the following error responses:

### 401 Unauthorized
```json
{
  "detail": "Could not validate credentials"
}
```

### 403 Forbidden
```json
{
  "detail": "Not enough permissions. Admin access required."
}
```

### 404 Not Found
```json
{
  "detail": "User with ID {id} not found"
}
```

### 400 Bad Request
```json
{
  "detail": "Error message describing the issue"
}
```

---

## Testing in Postman

1. **Set Base URL:** `http://127.0.0.1:9090`
2. **For authenticated endpoints:** Add header `Authorization: Bearer <your_token>`
3. **For POST/PUT requests:** Set `Content-Type: application/json` header
4. **Test each endpoint** and take screenshots for submission

---

## Notes

- Replace `9090` with your actual student ID's last 4 digits in the port configuration
- Run `python seed.py` once to create the database and demo accounts before testing
- Create an admin user first to get authentication token
- All timestamps are in ISO 8601 format

