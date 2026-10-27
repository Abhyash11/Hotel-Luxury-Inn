from app.extensions import db
from app.models.user import User, ROLE_ADMIN, ROLE_MANAGER, ROLE_CUSTOMER, ROLE_RECEPTION

def login(client, email, password='CorrectHorse123'):
    return client.post('/auth/staff-login',data={'email':email,'password':password},follow_redirects=False)

def test_staff_login_rejects_customers(client,make_user):
    make_user(email='customer@example.com',role=ROLE_CUSTOMER)
    assert login(client,'customer@example.com').status_code == 200

def test_admin_can_create_staff(client,make_user):
    make_user(email='admin@example.com',role=ROLE_ADMIN)
    assert login(client,'admin@example.com').status_code == 302
    response=client.post('/admin/staff/create',data={'full_name':'New Receptionist','email':'newstaff@example.com','role':ROLE_RECEPTION,'password':'LongPassword123'},follow_redirects=False)
    assert response.status_code == 302
    user=db.session.query(User).filter_by(email='newstaff@example.com').first()
    assert user is not None and user.check_password('LongPassword123')

def test_manager_read_only(client,make_user):
    make_user(email='manager@example.com',role=ROLE_MANAGER)
    assert login(client,'manager@example.com').status_code == 302
    assert client.get('/admin/staff').status_code == 200
    assert client.post('/admin/staff/create',data={'full_name':'X'}).status_code == 403

def test_staff_login_and_disable(client,make_user):
    admin=make_user(email='admin@example.com',role=ROLE_ADMIN)
    employee=make_user(email='staff@example.com',role=ROLE_RECEPTION)
    login(client,'admin@example.com')
    assert client.post(f'/admin/staff/{employee.id}/status').status_code == 302
    db.session.refresh(employee)
    assert not employee.active
    client.post('/auth/logout')
    assert login(client,'staff@example.com').status_code == 200
