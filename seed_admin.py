from core import create_app, db
from core.models import User

app = create_app()

with app.app_context():
    # Only create if no users exist
    if User.query.count() == 0:
        admin = User(username='admin', team_name='Super Admin', role='admin', is_approved=True)
        admin.set_password('admin123')
        db.session.add(admin)
        db.session.commit()
        print("Admin user created: admin / admin123")
    else:
        print("Database already has users.")
