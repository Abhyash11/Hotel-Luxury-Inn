"""Admin-only staff account changes; managers can view the directory."""
from email_validator import EmailNotValidError, validate_email
from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from . import bp
from ..auth.decorators import roles_required
from ..extensions import db
from ..models.user import User, STAFF_ROLES, ROLE_ADMIN, ROLE_MANAGER
from ..models.staff_permission import StaffPermission
from ..services.permissions import PERMISSIONS, ELIGIBLE, allowed
from ..services.audit import record

EDITABLE_ROLES = tuple(r for r in STAFF_ROLES if r != ROLE_ADMIN)

def _email(value):
    try:
        return validate_email(value.strip(), check_deliverability=False).normalized.lower()
    except (EmailNotValidError, AttributeError):
        return None

@bp.route('/staff')
@roles_required(ROLE_ADMIN, ROLE_MANAGER)
def staff_directory():
    people = db.session.scalars(select(User).where(User.role.in_(STAFF_ROLES)).order_by(User.full_name, User.id)).all()
    return render_template('admin/staff/directory.html', people=people, roles=EDITABLE_ROLES, permissions=PERMISSIONS, eligible=ELIGIBLE, allowed=allowed)

@bp.route('/staff/create', methods=['POST'])
@roles_required(ROLE_ADMIN)
def staff_create():
    name = request.form.get('full_name','').strip()
    email = _email(request.form.get('email',''))
    role = request.form.get('role','')
    password = request.form.get('password','')
    phone = request.form.get('phone','').strip()
    if not (1 <= len(name) <= 120 and email and len(email) <= 254 and role in EDITABLE_ROLES and 10 <= len(password) <= 128 and len(phone) <= 30):
        flash('Check the name, email, role and password (10–128 characters).', 'danger')
        return redirect(url_for('admin.staff_directory'))
    user = User(full_name=name,email=email,role=role,phone=phone or None,active=True)
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.flush()
        record('staff_created', current_user, f'user_id={user.id} role={role}')
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash('That email address is already in use.', 'danger')
        return redirect(url_for('admin.staff_directory'))
    flash('Staff account created.', 'success')
    return redirect(url_for('admin.staff_directory'))

@bp.route('/staff/<int:user_id>/update', methods=['POST'])
@roles_required(ROLE_ADMIN)
def staff_update(user_id):
    user = db.get_or_404(User,user_id)
    if user.role not in STAFF_ROLES:
        abort(404)
    name = request.form.get('full_name','').strip()
    email = _email(request.form.get('email',''))
    role = request.form.get('role','')
    phone = request.form.get('phone','').strip()
    if not (1 <= len(name) <= 120 and email and len(email) <= 254 and len(phone) <= 30):
        flash('Invalid staff details.', 'danger')
        return redirect(url_for('admin.staff_directory'))
    if user.role == ROLE_ADMIN:
        if role != ROLE_ADMIN:
            flash('Admin roles cannot be changed here.', 'danger')
            return redirect(url_for('admin.staff_directory'))
    elif role not in EDITABLE_ROLES:
        flash('Invalid staff role.', 'danger')
        return redirect(url_for('admin.staff_directory'))
    if user.role != role:
        for override in db.session.scalars(select(StaffPermission).where(StaffPermission.user_id == user.id)).all():
            db.session.delete(override)
    user.full_name, user.email, user.phone, user.role = name,email,phone or None,role
    try:
        record('staff_updated',current_user,f'user_id={user.id}')
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash('Email already in use.', 'danger')
        return redirect(url_for('admin.staff_directory'))
    flash('Staff details updated.', 'success')
    return redirect(url_for('admin.staff_directory'))

@bp.route('/staff/<int:user_id>/status', methods=['POST'])
@roles_required(ROLE_ADMIN)
def staff_status(user_id):
    user = db.get_or_404(User,user_id)
    if user.role not in STAFF_ROLES: abort(404)
    if user.id == current_user.id or user.role == ROLE_ADMIN:
        flash('Admin accounts cannot be deactivated here.', 'danger')
        return redirect(url_for('admin.staff_directory'))
    user.active = not user.active
    record('staff_status_changed',current_user,f'user_id={user.id} active={user.active}')
    db.session.commit()
    flash('Staff access updated.', 'success')
    return redirect(url_for('admin.staff_directory'))

@bp.route('/staff/<int:user_id>/password', methods=['POST'])
@roles_required(ROLE_ADMIN)
def staff_password(user_id):
    user = db.get_or_404(User,user_id)
    if user.role not in EDITABLE_ROLES: abort(403)
    password = request.form.get('password','')
    if not 10 <= len(password) <= 128:
        flash('Password must be 10–128 characters.', 'danger')
        return redirect(url_for('admin.staff_directory'))
    user.set_password(password)
    record('staff_password_reset',current_user,f'user_id={user.id}')
    db.session.commit()
    flash('Password reset. Give the new password securely to the employee.', 'success')
    return redirect(url_for('admin.staff_directory'))


@bp.route('/staff/<int:user_id>/permissions', methods=['POST'])
@roles_required(ROLE_ADMIN)
def staff_permissions(user_id):
    user = db.get_or_404(User, user_id)
    if user.role not in EDITABLE_ROLES:
        abort(403)
    selected = set(request.form.getlist('permissions'))
    if selected - set(PERMISSIONS):
        abort(400)
    # Only eligible permissions can be assigned. Role change cannot bypass this.
    if any(user.role not in ELIGIBLE[key] for key in selected):
        abort(400)
    for key in PERMISSIONS:
        existing = db.session.get(StaffPermission, (user.id, key))
        if user.role not in ELIGIBLE[key]:
            if existing:
                db.session.delete(existing)
            continue
        if existing is None:
            db.session.add(StaffPermission(user_id=user.id, permission=key, allowed=key in selected))
        else:
            existing.allowed = key in selected
    record('staff_permissions_changed', current_user, f'user_id={user.id} permissions={",".join(sorted(selected))}')
    db.session.commit()
    flash('Employee permissions updated.', 'success')
    return redirect(url_for('admin.staff_directory'))
