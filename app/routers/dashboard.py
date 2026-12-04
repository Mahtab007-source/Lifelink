from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.auth import get_current_user, get_current_admin
from app.models import User, Donor, BloodRequest, Donation, AnalyticsEvent, DonorStatus
from app.schemas import UserResponse
import csv
import io
import json

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/user")
def user_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Personal dashboard for donors/recipients
    total_donations = db.query(Donation).filter(Donation.donor_id == current_user.id).count()
    active_requests = db.query(BloodRequest).filter(BloodRequest.requester_id == current_user.id, BloodRequest.status != 'fulfilled').count()
    # Nearby blood group availability - simple radius-based count (requires user's lat/lon)
    nearby_availability = {}
    if current_user.latitude and current_user.longitude:
        max_km = float(__import__('os').getenv('DASHBOARD_NEARBY_KM', '20'))
        donors = db.query(Donor).join(User).filter(Donor.availability_status == DonorStatus.AVAILABLE, Donor.is_approved == True, User.is_active == True).all()
        for d in donors:
            u = d.user
            if u.latitude and u.longitude:
                from app.services.geo import haversine
                dist = haversine(current_user.latitude, current_user.longitude, u.latitude, u.longitude)
                if dist is not None and dist <= max_km:
                    nearby_availability[u.blood_group] = nearby_availability.get(u.blood_group, 0) + 1

    # Donation history snippet
    donations = db.query(Donation).filter(Donation.donor_id == current_user.id).order_by(Donation.donation_date.desc()).limit(10).all()
    donations_data = [{'id': d.id, 'units': d.units, 'donation_date': d.donation_date.isoformat()} for d in donations]

    return {
        'total_donations': total_donations,
        'active_requests': active_requests,
        'nearby_availability': nearby_availability,
        'donation_history': donations_data
    }


@router.get("/admin/analytics")
def admin_analytics(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    # Summarized analytics for admins
    total_registered_donors = db.query(Donor).count()
    total_requests_fulfilled = db.query(BloodRequest).filter(BloodRequest.status == 'fulfilled').count()

    # monthly donation trends (simple count by month)
    events = db.query(AnalyticsEvent).all()
    # naive aggregation
    monthly = {}
    for e in events:
        if e.event_type == 'donation_recorded':
            m = e.created_at.strftime('%Y-%m')
            monthly[m] = monthly.get(m, 0) + 1

    return {
        'total_registered_donors': total_registered_donors,
        'total_requests_fulfilled': total_requests_fulfilled,
        'monthly_donation_trends': monthly
    }


@router.get("/admin/export-report")
def admin_export_report(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin)
):
    # Export simple CSV report for donors
    donors = db.query(Donor).join(User).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['donor_id', 'name', 'email', 'blood_group', 'availability_status', 'is_approved'])
    for d in donors:
        u = d.user
        writer.writerow([d.id, u.name, u.email, u.blood_group, d.availability_status, d.is_approved])
    return Response(content=output.getvalue(), media_type='text/csv')
