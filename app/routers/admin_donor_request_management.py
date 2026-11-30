from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from typing import List, Optional
from app.database import get_db
from app.models import User, Donor, BloodRequest, RequestStatus, DonorStatus
from app.schemas import (
    DonorResponse, 
    BloodRequestResponse, 
    AdminDonorApproval,
    AdminRequestApproval,
    SystemActivityResponse
)
from app.auth import get_current_admin
from app.services.notifications import notify
from app.services.workflow import dispatch_alerts, transition

router = APIRouter(prefix="/admin", tags=["Admin - Donor & Request Management"])


# ============ Donor Registration Management ============

@router.get("/donors/pending", response_model=List[DonorResponse])
def get_pending_donor_registrations(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    View all pending donor registrations that need admin approval.
    """
    pending_donors = db.query(Donor).join(User).filter(
        and_(
            Donor.is_approved == False,
            User.role == "donor"
        )
    ).offset(skip).limit(limit).all()
    
    return pending_donors


@router.get("/donors/all", response_model=List[DonorResponse])
def get_all_donors(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    is_approved: Optional[bool] = None,
    availability_status: Optional[DonorStatus] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    View all donor registrations with optional filters.
    """
    query = db.query(Donor)
    
    if is_approved is not None:
        query = query.filter(Donor.is_approved == is_approved)
    if availability_status:
        query = query.filter(Donor.availability_status == availability_status)
    
    donors = query.offset(skip).limit(limit).all()
    return donors


# NOTE: static paths like /donors/availability MUST be declared before
# /donors/{donor_id}, otherwise FastAPI matches "availability" as donor_id
# and returns 422.
@router.get("/donors/availability", response_model=dict)
def get_donor_availability_stats(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Get detailed donor availability statistics.
    """
    available_count = db.query(Donor).filter(Donor.availability_status == DonorStatus.AVAILABLE).count()
    unavailable_count = db.query(Donor).filter(Donor.availability_status == DonorStatus.UNAVAILABLE).count()
    donated_recently_count = db.query(Donor).filter(Donor.availability_status == DonorStatus.DONATED_RECENTLY).count()
    
    return {
        "available": available_count,
        "unavailable": unavailable_count,
        "donated_recently": donated_recently_count,
        "total": available_count + unavailable_count + donated_recently_count
    }


@router.get("/donors/{donor_id}", response_model=DonorResponse)
def get_donor_by_id(
    donor_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    View a specific donor registration by ID.
    """
    donor = db.query(Donor).filter(Donor.id == donor_id).first()
    if not donor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Donor with ID {donor_id} not found"
        )
    return donor


@router.post("/donors/{donor_id}/approve", response_model=DonorResponse)
def approve_donor_registration(
    donor_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Approve a donor registration.
    """
    donor = db.query(Donor).filter(Donor.id == donor_id).first()
    if not donor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Donor with ID {donor_id} not found"
        )
    
    donor.is_approved = True
    # Also approve the user account
    user = db.query(User).filter(User.id == donor.user_id).first()
    if user:
        user.is_approved = True
        user.is_active = True
    
    db.commit()
    db.refresh(donor)

    # Analytics
    from app.services.analytics import log_event
    log_event(db, 'donor_approved', user_id=user.id if user else None, metadata={'donor_id': donor.id})
    if user:
        notify(db, user, "Donor profile approved", "You can now appear on the donor map and respond to requests.",
               kind="donor", sms=True)

    return donor


@router.post("/donors/{donor_id}/reject", response_model=DonorResponse)
def reject_donor_registration(
    donor_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Reject a donor registration.
    """
    donor = db.query(Donor).filter(Donor.id == donor_id).first()
    if not donor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Donor with ID {donor_id} not found"
        )
    
    donor.is_approved = False
    # Deactivate the user account
    user = db.query(User).filter(User.id == donor.user_id).first()
    if user:
        user.is_approved = False
    
    db.commit()
    db.refresh(donor)

    # Analytics
    from app.services.analytics import log_event
    log_event(db, 'donor_rejected', user_id=user.id if user else None, metadata={'donor_id': donor.id})
    if user:
        notify(db, user, "Donor profile not approved", "Please contact the blood bank administrator for details.", kind="donor")

    return donor


# ============ Blood Request Management ============

@router.get("/blood-requests", response_model=List[BloodRequestResponse])
def get_all_blood_requests(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    status: Optional[RequestStatus] = None,
    blood_group: Optional[str] = None,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    View all blood requests with optional filters.
    """
    query = db.query(BloodRequest)
    
    if status:
        query = query.filter(BloodRequest.status == status)
    if blood_group:
        query = query.filter(BloodRequest.blood_group == blood_group)
    
    requests = query.order_by(BloodRequest.created_at.desc()).offset(skip).limit(limit).all()
    return requests


@router.get("/blood-requests/{request_id}", response_model=BloodRequestResponse)
def get_blood_request_by_id(
    request_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    View a specific blood request by ID.
    """
    blood_request = db.query(BloodRequest).filter(BloodRequest.id == request_id).first()
    if not blood_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Blood request with ID {request_id} not found"
        )
    return blood_request


@router.post("/blood-requests/{request_id}/approve", response_model=BloodRequestResponse)
def approve_blood_request(
    request_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Approve a blood request.
    """
    blood_request = db.query(BloodRequest).filter(BloodRequest.id == request_id).first()
    if not blood_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Blood request with ID {request_id} not found"
        )
    
    if transition(db, blood_request, RequestStatus.APPROVED, admin):
        dispatch_alerts(db, blood_request)
        db.refresh(blood_request)
    return blood_request


@router.post("/blood-requests/{request_id}/reject", response_model=BloodRequestResponse)
def reject_blood_request(
    request_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Reject a blood request.
    """
    blood_request = db.query(BloodRequest).filter(BloodRequest.id == request_id).first()
    if not blood_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Blood request with ID {request_id} not found"
        )
    
    transition(db, blood_request, RequestStatus.REJECTED, admin)
    return blood_request


@router.put("/blood-requests/{request_id}/status", response_model=BloodRequestResponse)
def update_blood_request_status(
    request_id: int,
    status_update: AdminRequestApproval,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Update blood request status (approve, reject, mark as fulfilled, etc.).
    """
    blood_request = db.query(BloodRequest).filter(BloodRequest.id == request_id).first()
    if not blood_request:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Blood request with ID {request_id} not found"
        )
    
    if transition(db, blood_request, status_update.status, admin):
        dispatch_alerts(db, blood_request)
        db.refresh(blood_request)
    return blood_request


# ============ System Activity Monitoring ============

@router.get("/system-activity", response_model=SystemActivityResponse)
def get_system_activity(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    """
    Monitor system activity including donor availability and number of active requests.
    Provides comprehensive analytics for admin dashboard.
    """
    # Total users
    total_users = db.query(User).count()
    
    # Total donors
    total_donors = db.query(Donor).count()
    approved_donors = db.query(Donor).filter(Donor.is_approved == True).count()
    pending_donor_registrations = db.query(Donor).filter(Donor.is_approved == False).count()
    
    # Blood requests statistics
    total_blood_requests = db.query(BloodRequest).count()
    pending_requests = db.query(BloodRequest).filter(BloodRequest.status == RequestStatus.PENDING).count()
    approved_requests = db.query(BloodRequest).filter(BloodRequest.status == RequestStatus.APPROVED).count()
    fulfilled_requests = db.query(BloodRequest).filter(BloodRequest.status == RequestStatus.FULFILLED).count()
    
    # Donor availability by blood group
    available_donors_by_blood_group = {}
    blood_groups = db.query(User.blood_group).distinct().filter(
        User.blood_group.isnot(None),
        User.role == "donor",
        User.is_approved == True,
        User.is_active == True
    ).all()
    
    for (bg,) in blood_groups:
        if bg:
            available_count = db.query(Donor).join(User).filter(
                and_(
                    User.blood_group == bg,
                    Donor.availability_status == DonorStatus.AVAILABLE,
                    Donor.is_approved == True,
                    User.is_active == True
                )
            ).count()
            available_donors_by_blood_group[bg] = available_count
    
    # Active donors count (available donors)
    active_donors_count = db.query(Donor).filter(
        Donor.availability_status == DonorStatus.AVAILABLE,
        Donor.is_approved == True
    ).count()
    
    return SystemActivityResponse(
        total_users=total_users,
        total_donors=total_donors,
        approved_donors=approved_donors,
        pending_donor_registrations=pending_donor_registrations,
        total_blood_requests=total_blood_requests,
        pending_requests=pending_requests,
        approved_requests=approved_requests,
        fulfilled_requests=fulfilled_requests,
        available_donors_by_blood_group=available_donors_by_blood_group,
        active_donors_count=active_donors_count
    )
