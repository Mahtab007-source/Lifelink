# API Quick Reference Guide

## Base URL
```
http://127.0.0.1:9090
```

## Authentication Header (for all admin endpoints)
```
Authorization: Bearer <token>
```

---

## Feature 1: Admin User Role Management APIs

| # | Method | Endpoint | Description |
|---|--------|----------|-------------|
| 1 | GET | `/admin/users/` | Get all users (with filters) |
| 2 | GET | `/admin/users/{user_id}` | Get user by ID |
| 3 | PUT | `/admin/users/{user_id}/role` | Update user role/permissions |
| 4 | POST | `/admin/users/{user_id}/approve-donor` | Approve donor registration |
| 5 | POST | `/admin/users/{user_id}/deactivate` | Deactivate user |
| 6 | POST | `/admin/users/{user_id}/activate` | Activate user |
| 7 | POST | `/admin/users/{user_id}/assign-admin` | Assign admin privileges |

---

## Feature 2: Admin Donor Registration & Blood Request Management APIs

| # | Method | Endpoint | Description |
|---|--------|----------|-------------|
| 8 | GET | `/admin/donors/pending` | Get pending donor registrations |
| 9 | GET | `/admin/donors/all` | Get all donors (with filters) |
| 10 | GET | `/admin/donors/{donor_id}` | Get donor by ID |
| 11 | POST | `/admin/donors/{donor_id}/approve` | Approve donor registration |
| 12 | POST | `/admin/donors/{donor_id}/reject` | Reject donor registration |
| 13 | GET | `/admin/blood-requests` | Get all blood requests (with filters) |
| 14 | GET | `/admin/blood-requests/{request_id}` | Get blood request by ID |
| 15 | POST | `/admin/blood-requests/{request_id}/approve` | Approve blood request |
| 16 | POST | `/admin/blood-requests/{request_id}/reject` | Reject blood request |
| 17 | PUT | `/admin/blood-requests/{request_id}/status` | Update request status |
| 18 | GET | `/admin/system-activity` | Get system activity analytics |
| 19 | GET | `/admin/donors/availability` | Get donor availability stats |

---

## Authentication API

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/login` | Login and get JWT token |

---

## Postman Testing Checklist

### Step 1: Login
- [ ] POST `/auth/login` with email and password
- [ ] Copy `access_token` from response
- [ ] Screenshot: Login request and response

### Feature 1 APIs (User Management)
- [ ] GET `/admin/users/` - Get all users
- [ ] GET `/admin/users/{user_id}` - Get specific user
- [ ] PUT `/admin/users/{user_id}/role` - Update user role
- [ ] POST `/admin/users/{user_id}/approve-donor` - Approve donor
- [ ] POST `/admin/users/{user_id}/deactivate` - Deactivate user
- [ ] POST `/admin/users/{user_id}/activate` - Activate user
- [ ] POST `/admin/users/{user_id}/assign-admin` - Assign admin
- [ ] Screenshot: Each API request and response

### Feature 2 APIs (Donor & Request Management)
- [ ] GET `/admin/donors/pending` - Pending donors
- [ ] GET `/admin/donors/all` - All donors
- [ ] GET `/admin/donors/{donor_id}` - Specific donor
- [ ] POST `/admin/donors/{donor_id}/approve` - Approve donor
- [ ] POST `/admin/donors/{donor_id}/reject` - Reject donor
- [ ] GET `/admin/blood-requests` - All requests
- [ ] GET `/admin/blood-requests/{request_id}` - Specific request
- [ ] POST `/admin/blood-requests/{request_id}/approve` - Approve request
- [ ] POST `/admin/blood-requests/{request_id}/reject` - Reject request
- [ ] PUT `/admin/blood-requests/{request_id}/status` - Update status
- [ ] GET `/admin/system-activity` - System analytics
- [ ] GET `/admin/donors/availability` - Availability stats
- [ ] Screenshot: Each API request and response

---

## Sample Request Bodies

### Login
```json
{
  "email": "admin@blooddonation.com",
  "password": "admin123"
}
```

### Update User Role
```json
{
  "role": "admin",
  "is_active": true,
  "is_approved": true
}
```

### Update Request Status
```json
{
  "status": "approved"
}
```

---

## Common Query Parameters

- `skip`: Number of records to skip (default: 0)
- `limit`: Maximum records to return (default: 100)
- `role`: Filter by role (admin, donor, recipient)
- `is_active`: Filter by active status (true/false)
- `is_approved`: Filter by approval status (true/false)
- `status`: Filter by request status (pending, approved, rejected, fulfilled, cancelled)
- `blood_group`: Filter by blood group (O+, O-, A+, A-, B+, B-, AB+, AB-)
- `availability_status`: Filter by donor availability (available, unavailable, donated_recently)

