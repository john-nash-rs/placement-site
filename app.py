#!/usr/bin/env python3
"""
NIET MCA Placement Portal
A comprehensive placement management system for NIET Greater Noida MCA Department
"""

from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import os
import sqlite3
import uuid
from functools import wraps
import json
import random
from io import BytesIO

app = Flask(__name__)
app.config['SECRET_KEY'] = 'niet-mca-placement-portal-2025'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

# Database Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # student, company, admin
    is_approved = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    roll_number = db.Column(db.String(20), unique=True, nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    phone = db.Column(db.String(15))
    skills = db.Column(db.Text)  # JSON string
    resume_filename = db.Column(db.String(255))
    linkedin = db.Column(db.String(255))
    github = db.Column(db.String(255))
    cgpa = db.Column(db.Float)
    projects = db.Column(db.Text)  # JSON string
    publications = db.Column(db.Text)  # JSON string
    
    user = db.relationship('User', backref=db.backref('student', uselist=False))

class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    website = db.Column(db.String(255))
    contact_person = db.Column(db.String(100))
    phone = db.Column(db.String(15))
    industry = db.Column(db.String(100))
    
    user = db.relationship('User', backref=db.backref('company', uselist=False))

class Job(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('company.id'), nullable=False)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    required_skills = db.Column(db.Text)  # JSON string
    min_semester = db.Column(db.Integer, default=1)
    location = db.Column(db.String(100))
    salary_min = db.Column(db.Float)
    salary_max = db.Column(db.Float)
    application_deadline = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    company = db.relationship('Company', backref='jobs')

class Application(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey('job.id'), nullable=False)
    status = db.Column(db.String(20), default='applied')  # applied, shortlisted, interview, rejected, selected
    applied_at = db.Column(db.DateTime, default=datetime.utcnow)
    notes = db.Column(db.Text)
    
    student = db.relationship('Student', backref='applications')
    job = db.relationship('Job', backref='applications')

class Training(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    instructor = db.Column(db.String(100))
    duration = db.Column(db.String(50))
    start_date = db.Column(db.DateTime)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Announcement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    priority = db.Column(db.String(20), default='medium')  # high, medium, low
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@app.template_filter('from_json')
def from_json_filter(value):
    try:
        return json.loads(value)
    except Exception:
        return []
    
@app.template_filter('get_student')
def get_student(user_id):
    return Student.query.filter_by(user_id=user_id).first()

@app.template_filter('check_application')
def check_application(job_id, student_id):
    return Application.query.filter_by(job_id=job_id, student_id=student_id).first() is not None

# Authentication decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(role):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            user = User.query.get(session['user_id'])
            if user.role != role:
                flash('Access denied. Insufficient permissions.', 'error')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

# Routes
@app.route('/')
def index():
    announcements = Announcement.query.filter_by(is_active=True).order_by(Announcement.created_at.desc()).limit(5).all()
    stats = {
        'total_students': Student.query.count(),
        'total_companies': Company.query.filter_by(user_id=User.query.filter_by(is_approved=True).first().id if User.query.filter_by(is_approved=True).first() else 0).count(),
        'active_jobs': Job.query.filter_by(is_active=True).count(),
        'total_applications': Application.query.count()
    }
    return render_template('index.html', announcements=announcements, stats=stats)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            if not user.is_approved and user.role == 'company':
                flash('Your account is pending approval from admin.', 'warning')
                return redirect(url_for('login'))
            
            session['user_id'] = user.id
            session['user_role'] = user.role
            flash('Login successful!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password.', 'error')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']
        
        # Check if user already exists
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'error')
            return redirect(url_for('register'))
        
        # Create user
        user = User(
            email=email,
            password_hash=generate_password_hash(password),
            role=role,
            is_approved=True if role != 'company' else False
        )
        db.session.add(user)
        db.session.commit()
        
        # Create role-specific profile
        if role == 'student':
            student = Student(
                user_id=user.id,
                name=request.form['name'],
                roll_number=request.form['roll_number'],
                semester=int(request.form['semester']),
                phone=request.form.get('phone', ''),
                skills='[]',
                projects='[]',
                publications='[]'
            )
            db.session.add(student)
        elif role == 'company':
            company = Company(
                user_id=user.id,
                name=request.form['company_name'],
                description=request.form.get('description', ''),
                website=request.form.get('website', ''),
                contact_person=request.form['contact_person'],
                phone=request.form.get('phone', ''),
                industry=request.form.get('industry', '')
            )
            db.session.add(company)
        
        db.session.commit()
        
        if role == 'company':
            flash('Registration successful! Your account is pending admin approval.', 'success')
        else:
            flash('Registration successful! You can now login.', 'success')
        
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/dashboard')
@login_required
def dashboard():
    user = User.query.get(session['user_id'])
    
    if user.role == 'student':
        student = Student.query.filter_by(user_id=user.id).first()
        recent_jobs = Job.query.filter(Job.is_active == True, Job.min_semester <= student.semester).order_by(Job.created_at.desc()).limit(5).all()
        my_applications = Application.query.filter_by(student_id=student.id).order_by(Application.applied_at.desc()).limit(5).all()
        return render_template('student_dashboard.html', student=student, recent_jobs=recent_jobs, my_applications=my_applications)
    
    elif user.role == 'company':
        company = Company.query.filter_by(user_id=user.id).first()
        my_jobs = Job.query.filter_by(company_id=company.id).order_by(Job.created_at.desc()).all()
        total_applications = Application.query.join(Job).filter(Job.company_id == company.id).count()
        return render_template('company_dashboard.html', company=company, my_jobs=my_jobs, total_applications=total_applications)
    
    elif user.role == 'admin':
        stats = {
            'total_students': Student.query.count(),
            'total_companies': Company.query.count(),
            'pending_companies': Company.query.join(User).filter(User.is_approved == False).count(),
            'active_jobs': Job.query.filter_by(is_active=True).count(),
            'total_applications': Application.query.count()
        }
        recent_applications = Application.query.order_by(Application.applied_at.desc()).limit(10).all()
        return render_template('admin_dashboard.html', stats=stats, recent_applications=recent_applications)

@app.route('/jobs')
@login_required
def jobs():
    user = User.query.get(session['user_id'])
    
    # Get filter parameters
    search = request.args.get('search', '')
    location = request.args.get('location', '')
    min_salary = request.args.get('min_salary', type=float)
    
    # Base query
    query = Job.query.filter_by(is_active=True)
    
    # Apply filters
    if search:
        query = query.filter(Job.title.contains(search) | Job.description.contains(search))
    if location:
        query = query.filter(Job.location.contains(location))
    if min_salary:
        query = query.filter(Job.salary_min >= min_salary)
    
    # For students, only show jobs they're eligible for
    if user.role == 'student':
        student = Student.query.filter_by(user_id=user.id).first()
        query = query.filter(Job.min_semester <= student.semester)
    
    jobs = query.order_by(Job.created_at.desc()).all()
    
    # Get unique locations for filter dropdown
    locations = db.session.query(Job.location).filter(Job.location.isnot(None), Job.is_active == True).distinct().all()
    locations = [loc[0] for loc in locations if loc[0]]
    
    return render_template('jobs.html', jobs=jobs, locations=locations, 
                         search=search, location=location, min_salary=min_salary)

@app.route('/job/<int:job_id>')
@login_required
def job_detail(job_id):
    job = Job.query.get_or_404(job_id)
    user = User.query.get(session['user_id'])
    
    # Check if student has already applied
    has_applied = False
    if user.role == 'student':
        student = Student.query.filter_by(user_id=user.id).first()
        has_applied = Application.query.filter_by(student_id=student.id, job_id=job_id).first() is not None
    
    return render_template('job_detail.html', job=job, has_applied=has_applied)

@app.route('/apply/<int:job_id>', methods=['POST'])
@login_required
@role_required('student')
def apply_job(job_id):
    student = Student.query.filter_by(user_id=session['user_id']).first()
    job = Job.query.get_or_404(job_id)
    
    # Check if already applied
    existing_application = Application.query.filter_by(student_id=student.id, job_id=job_id).first()
    if existing_application:
        flash('You have already applied for this job.', 'warning')
        return redirect(url_for('job_detail', job_id=job_id))
    
    # Check eligibility
    if student.semester < job.min_semester:
        flash('You are not eligible for this job based on semester requirements.', 'error')
        return redirect(url_for('job_detail', job_id=job_id))
    
    application = Application(student_id=student.id, job_id=job_id)
    db.session.add(application)
    db.session.commit()
    
    flash('Application submitted successfully!', 'success')
    return redirect(url_for('my_applications'))

@app.route('/my-applications')
@login_required
@role_required('student')
def my_applications():
    student = Student.query.filter_by(user_id=session['user_id']).first()
    applications = Application.query.filter_by(student_id=student.id).order_by(Application.applied_at.desc()).all()
    return render_template('my_applications.html', applications=applications)

@app.route('/post-job', methods=['GET', 'POST'])
@login_required
@role_required('company')
def post_job():
    if request.method == 'POST':
        company = Company.query.filter_by(user_id=session['user_id']).first()
        
        # Parse skills from comma-separated string
        skills_str = request.form['required_skills']
        skills_list = [skill.strip() for skill in skills_str.split(',') if skill.strip()]
        
        job = Job(
            company_id=company.id,
            title=request.form['title'],
            description=request.form['description'],
            required_skills=json.dumps(skills_list),
            min_semester=int(request.form['min_semester']),
            location=request.form['location'],
            salary_min=float(request.form['salary_min']) if request.form['salary_min'] else None,
            salary_max=float(request.form['salary_max']) if request.form['salary_max'] else None,
            application_deadline=datetime.strptime(request.form['application_deadline'], '%Y-%m-%d') if request.form['application_deadline'] else None
        )
        db.session.add(job)
        db.session.commit()
        
        flash('Job posted successfully!', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('post_job.html')

@app.route('/job-applicants/<int:job_id>')
@login_required
@role_required('company')
def job_applicants(job_id):
    company = Company.query.filter_by(user_id=session['user_id']).first()
    job = Job.query.filter_by(id=job_id, company_id=company.id).first_or_404()
    
    applications = Application.query.filter_by(job_id=job_id).order_by(Application.applied_at.desc()).all()
    return render_template('job_applicants.html', job=job, applications=applications)

@app.route('/update-application-status', methods=['POST'])
@login_required
@role_required('company')
def update_application_status():
    application_id = request.form['application_id']
    new_status = request.form['status']
    
    application = Application.query.get_or_404(application_id)
    
    # Verify the company owns this job
    company = Company.query.filter_by(user_id=session['user_id']).first()
    if application.job.company_id != company.id:
        flash('Unauthorized access.', 'error')
        return redirect(url_for('dashboard'))
    
    application.status = new_status
    application.notes = request.form.get('notes', '')
    db.session.commit()
    
    flash('Application status updated successfully!', 'success')
    return redirect(url_for('job_applicants', job_id=application.job_id))

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = User.query.get(session['user_id'])
    
    if request.method == 'POST':
        if user.role == 'student':
            student = Student.query.filter_by(user_id=user.id).first()
            
            # Update basic info
            student.name = request.form['name']
            student.phone = request.form['phone']
            student.linkedin = request.form.get('linkedin', '')
            student.github = request.form.get('github', '')
            student.cgpa = float(request.form['cgpa']) if request.form['cgpa'] else None
            
            # Update skills
            skills_str = request.form['skills']
            skills_list = [skill.strip() for skill in skills_str.split(',') if skill.strip()]
            student.skills = json.dumps(skills_list)
            
            # Update projects
            projects_data = []
            project_titles = request.form.getlist('project_title')
            project_descriptions = request.form.getlist('project_description')
            for title, desc in zip(project_titles, project_descriptions):
                if title.strip():
                    projects_data.append({'title': title.strip(), 'description': desc.strip()})
            student.projects = json.dumps(projects_data)
            
            # Update publications
            publications_data = []
            pub_titles = request.form.getlist('publication_title')
            pub_journals = request.form.getlist('publication_journal')
            for title, journal in zip(pub_titles, pub_journals):
                if title.strip():
                    publications_data.append({'title': title.strip(), 'journal': journal.strip()})
            student.publications = json.dumps(publications_data)
            
            db.session.commit()
            flash('Profile updated successfully!', 'success')
        
        elif user.role == 'company':
            company = Company.query.filter_by(user_id=user.id).first()
            
            company.name = request.form['name']
            company.description = request.form['description']
            company.website = request.form.get('website', '')
            company.contact_person = request.form['contact_person']
            company.phone = request.form['phone']
            company.industry = request.form.get('industry', '')
            
            db.session.commit()
            flash('Profile updated successfully!', 'success')
    
    if user.role == 'student':
        student = Student.query.filter_by(user_id=user.id).first()
        return render_template('student_profile.html', student=student)
    elif user.role == 'company':
        company = Company.query.filter_by(user_id=user.id).first()
        return render_template('company_profile.html', company=company)
    else:
        return redirect(url_for('dashboard'))

@app.route('/admin/companies')
@login_required
@role_required('admin')
def admin_companies():
    companies = Company.query.join(User).order_by(Company.id.desc()).all()
    return render_template('admin_companies.html', companies=companies)

@app.route('/admin/approve-company/<int:company_id>')
@login_required
@role_required('admin')
def approve_company(company_id):
    company = Company.query.get_or_404(company_id)
    company.user.is_approved = True
    db.session.commit()
    flash('Company approved successfully!', 'success')
    return redirect(url_for('admin_companies'))

@app.route('/admin/statistics')
@login_required
@role_required('admin')
def admin_statistics():
    # Placement statistics
    total_students = Student.query.count()
    total_applications = Application.query.count()
    selected_applications = Application.query.filter_by(status='selected').count()
    
    # Salary statistics (mock data for demo)
    salary_data = {
        'highest_package': 12.5,  # in LPA
        'average_package': 6.8,
        'companies_visited': Company.query.filter_by(user_id=User.query.filter_by(is_approved=True).first().id if User.query.filter_by(is_approved=True).first() else 0).count()
    }
    
    # Applications by semester
    semester_stats = {}
    for sem in range(1, 5):
        semester_stats[f'Semester {sem}'] = Application.query.join(Student).filter(Student.semester == sem).count()
    
    return render_template('admin_statistics.html', 
                         total_students=total_students,
                         total_applications=total_applications,
                         selected_applications=selected_applications,
                         salary_data=salary_data,
                         semester_stats=semester_stats)

@app.route('/training-programs')
@login_required
def training_programs():
    programs = Training.query.filter_by(is_active=True).order_by(Training.start_date.desc()).all()
    return render_template('training_programs.html', programs=programs)

@app.route('/admin/manage-training', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def manage_training():
    if request.method == 'POST':
        training = Training(
            title=request.form['title'],
            description=request.form['description'],
            instructor=request.form['instructor'],
            duration=request.form['duration'],
            start_date=datetime.strptime(request.form['start_date'], '%Y-%m-%d') if request.form['start_date'] else None
        )
        db.session.add(training)
        db.session.commit()
        flash('Training program added successfully!', 'success')
        return redirect(url_for('manage_training'))
    
    programs = Training.query.order_by(Training.created_at.desc()).all()
    return render_template('manage_training.html', programs=programs)

@app.route('/admin/announcements', methods=['GET', 'POST'])
@login_required
@role_required('admin')
def manage_announcements():
    if request.method == 'POST':
        announcement = Announcement(
            title=request.form['title'],
            content=request.form['content'],
            priority=request.form['priority']
        )
        db.session.add(announcement)
        db.session.commit()
        flash('Announcement created successfully!', 'success')
        return redirect(url_for('manage_announcements'))
    
    announcements = Announcement.query.order_by(Announcement.created_at.desc()).all()
    return render_template('manage_announcements.html', announcements=announcements)

@app.route('/api/suggest-skills')
@login_required
def suggest_skills():
    """AI-powered skill suggestions based on input keywords"""
    query = request.args.get('q', '').lower()
    
    # Mock AI skill suggestions - in production, this would use an LLM
    skill_database = [
        'Python', 'Java', 'JavaScript', 'React', 'Node.js', 'Express.js',
        'MongoDB', 'PostgreSQL', 'MySQL', 'HTML', 'CSS', 'Bootstrap',
        'Tailwind CSS', 'Git', 'Docker', 'AWS', 'Azure', 'Machine Learning',
        'Data Science', 'Pandas', 'NumPy', 'Scikit-learn', 'TensorFlow',
        'PyTorch', 'Flask', 'Django', 'Spring Boot', 'Android', 'iOS',
        'Flutter', 'React Native', 'C++', 'C#', '.NET', 'PHP', 'Laravel',
        'Angular', 'Vue.js', 'REST API', 'GraphQL', 'Microservices'
    ]
    
    suggestions = [skill for skill in skill_database if query in skill.lower()]
    return jsonify(suggestions[:10])  # Return top 10 suggestions

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('index'))

# Initialize database and add sample data
def init_db():
    db.create_all()
    
    # Check if data already exists
    if User.query.count() > 0:
        return
    
    # Create admin user
    admin = User(
        email='admin@niet.co.in',
        password_hash=generate_password_hash('admin123'),
        role='admin'
    )
    db.session.add(admin)
    
    # Create sample students
    students_data = [
        {'name': 'Aarav Sharma', 'roll': 'MCA21001', 'sem': 4, 'email': 'aarav@student.niet.co.in', 'skills': ['Python', 'Machine Learning', 'Django']},
        {'name': 'Priya Singh', 'roll': 'MCA21002', 'sem': 4, 'email': 'priya@student.niet.co.in', 'skills': ['Java', 'Spring Boot', 'React']},
        {'name': 'Arjun Patel', 'roll': 'MCA21003', 'sem': 3, 'email': 'arjun@student.niet.co.in', 'skills': ['JavaScript', 'Node.js', 'MongoDB']},
        {'name': 'Sneha Gupta', 'roll': 'MCA22001', 'sem': 2, 'email': 'sneha@student.niet.co.in', 'skills': ['C++', 'Data Structures', 'Algorithms']},
        {'name': 'Rohit Kumar', 'roll': 'MCA22002', 'sem': 2, 'email': 'rohit@student.niet.co.in', 'skills': ['Python', 'Flask', 'PostgreSQL']}
    ]
    
    for student_data in students_data:
        user = User(
            email=student_data['email'],
            password_hash=generate_password_hash('student123'),
            role='student'
        )
        db.session.add(user)
        db.session.commit()
        
        student = Student(
            user_id=user.id,
            name=student_data['name'],
            roll_number=student_data['roll'],
            semester=student_data['sem'],
            phone=f'+91-98765{random.randint(10000, 99999)}',
            skills=json.dumps(student_data['skills']),
            cgpa=round(random.uniform(7.5, 9.5), 2),
            projects=json.dumps([
                {'title': f'Project {i}', 'description': f'Description for project {i}'} 
                for i in range(1, random.randint(2, 4))
            ]),
            publications=json.dumps([
                {'title': 'Research Paper on AI', 'journal': 'International Journal of Computer Science'}
            ] if random.choice([True, False]) else [])
        )
        db.session.add(student)
    
    # Create sample companies
    companies_data = [
        {'name': 'TechCorp Solutions', 'email': 'hr@techcorp.com', 'person': 'John Smith', 'industry': 'Software'},
        {'name': 'DataVision Labs', 'email': 'careers@datavision.com', 'person': 'Sarah Johnson', 'industry': 'Data Analytics'},
        {'name': 'CloudFirst Technologies', 'email': 'recruitment@cloudfirst.in', 'person': 'Rajesh Mehta', 'industry': 'Cloud Computing'},
        {'name': 'InnovateSoft', 'email': 'jobs@innovatesoft.co.in', 'person': 'Priya Nair', 'industry': 'Product Development'}
    ]
    
    for company_data in companies_data:
        user = User(
            email=company_data['email'],
            password_hash=generate_password_hash('company123'),
            role='company'
        )
        db.session.add(user)
        db.session.commit()
        
        company = Company(
            user_id=user.id,
            name=company_data['name'],
            description=f"{company_data['name']} is a leading company in {company_data['industry']}",
            contact_person=company_data['person'],
            phone=f'+91-11-{random.randint(10000000, 99999999)}',
            industry=company_data['industry'],
            website=f"https://{company_data['name'].lower().replace(' ', '')}.com"
        )
        db.session.add(company)
    
    db.session.commit()
    
    # Create sample jobs
    jobs_data = [
        {
            'title': 'Software Developer',
            'description': 'We are looking for a skilled software developer to join our team. You will be responsible for developing and maintaining web applications.',
            'skills': ['Python', 'Django', 'JavaScript', 'HTML', 'CSS'],
            'min_semester': 3,
            'location': 'Noida',
            'salary_min': 4.5,
            'salary_max': 7.0
        },
        {
            'title': 'Data Analyst',
            'description': 'Join our data team to analyze complex datasets and provide insights for business decisions.',
            'skills': ['Python', 'Pandas', 'SQL', 'Tableau', 'Statistics'],
            'min_semester': 4,
            'location': 'Gurgaon',
            'salary_min': 5.0,
            'salary_max': 8.0
        },
        {
            'title': 'Full Stack Developer',
            'description': 'Develop end-to-end web applications using modern technologies.',
            'skills': ['React', 'Node.js', 'MongoDB', 'Express.js', 'JavaScript'],
            'min_semester': 3,
            'location': 'Bangalore',
            'salary_min': 6.0,
            'salary_max': 9.0
        },
        {
            'title': 'Cloud Engineer',
            'description': 'Work with cloud technologies to build scalable infrastructure.',
            'skills': ['AWS', 'Docker', 'Kubernetes', 'Python', 'Linux'],
            'min_semester': 4,
            'location': 'Hyderabad',
            'salary_min': 7.0,
            'salary_max': 12.0
        }
    ]
    
    companies = Company.query.all()
    for i, job_data in enumerate(jobs_data):
        company = companies[i % len(companies)]
        job = Job(
            company_id=company.id,
            title=job_data['title'],
            description=job_data['description'],
            required_skills=json.dumps(job_data['skills']),
            min_semester=job_data['min_semester'],
            location=job_data['location'],
            salary_min=job_data['salary_min'],
            salary_max=job_data['salary_max'],
            application_deadline=datetime.utcnow() + timedelta(days=30)
        )
        db.session.add(job)
    
    # Create sample applications
    students = Student.query.all()
    jobs = Job.query.all()
    statuses = ['applied', 'shortlisted', 'interview', 'selected', 'rejected']
    
    for student in students[:3]:  # First 3 students apply for jobs
        for job in jobs[:2]:  # Apply for first 2 jobs
            application = Application(
                student_id=student.id,
                job_id=job.id,
                status=random.choice(statuses),
                applied_at=datetime.utcnow() - timedelta(days=random.randint(1, 15))
            )
            db.session.add(application)
    
    # Create sample training programs
    training_programs = [
        {
            'title': 'Advanced Python Programming',
            'description': 'Master advanced Python concepts and frameworks.',
            'instructor': 'Dr. Amit Kumar',
            'duration': '4 weeks',
            'start_date': datetime.utcnow() + timedelta(days=10)
        },
        {
            'title': 'Machine Learning Fundamentals',
            'description': 'Learn the basics of machine learning and data science.',
            'instructor': 'Prof. Sunita Sharma',
            'duration': '6 weeks',
            'start_date': datetime.utcnow() + timedelta(days=20)
        },
        {
            'title': 'Web Development Bootcamp',
            'description': 'Complete bootcamp covering frontend and backend development.',
            'instructor': 'Mr. Rahul Verma',
            'duration': '8 weeks',
            'start_date': datetime.utcnow() + timedelta(days=5)
        }
    ]
    
    for training_data in training_programs:
        training = Training(**training_data)
        db.session.add(training)
    
    # Create sample announcements
    announcements = [
        {
            'title': 'Placement Drive 2025',
            'content': 'TechCorp Solutions will be visiting campus on March 15, 2025 for recruitment. Eligible students should register by March 10.',
            'priority': 'high'
        },
        {
            'title': 'Resume Writing Workshop',
            'content': 'Join us for a comprehensive resume writing workshop on March 5, 2025 at 2:00 PM in the seminar hall.',
            'priority': 'medium'
        },
        {
            'title': 'Industry Expert Talk',
            'content': 'Mr. John Smith from TechCorp will deliver a talk on "Future of Software Development" on March 8, 2025.',
            'priority': 'medium'
        }
    ]
    
    for announcement_data in announcements:
        announcement = Announcement(**announcement_data)
        db.session.add(announcement)
    
    db.session.commit()
    print("Database initialized with sample data!")

# HTML Templates (create these in templates/ directory)

# Base template
BASE_TEMPLATE = '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}NIET MCA Placement Portal{% endblock %}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css" rel="stylesheet">
    <style>
        .niet-blue { background-color: #1e40af; }
        .niet-light-blue { background-color: #3b82f6; }
    </style>
</head>
<body class="bg-gray-50">
    <!-- Navigation -->
    <nav class="bg-blue-800 shadow-lg">
        <div class="max-w-7xl mx-auto px-4">
            <div class="flex justify-between h-16">
                <div class="flex items-center">
                    <a href="{{ url_for('index') }}" class="flex items-center space-x-3">
                        <div class="w-10 h-10 bg-white rounded-lg flex items-center justify-center">
                            <i class="fas fa-graduation-cap text-blue-800 text-xl"></i>
                        </div>
                        <div class="text-white">
                            <div class="font-bold text-lg">NIET MCA</div>
                            <div class="text-xs text-blue-200">Placement Portal</div>
                        </div>
                    </a>
                </div>
                
                <div class="hidden md:flex items-center space-x-8">
                    <a href="{{ url_for('index') }}" class="text-white hover:text-blue-200 transition-colors">Home</a>
                    {% if session.user_id %}
                        <a href="{{ url_for('dashboard') }}" class="text-white hover:text-blue-200 transition-colors">Dashboard</a>
                        <a href="{{ url_for('jobs') }}" class="text-white hover:text-blue-200 transition-colors">Jobs</a>
                        {% if session.user_role == 'student' %}
                            <a href="{{ url_for('my_applications') }}" class="text-white hover:text-blue-200 transition-colors">My Applications</a>
                        {% endif %}
                        <a href="{{ url_for('training_programs') }}" class="text-white hover:text-blue-200 transition-colors">Training</a>
                        <a href="{{ url_for('profile') }}" class="text-white hover:text-blue-200 transition-colors">Profile</a>
                        <a href="{{ url_for('logout') }}" class="bg-red-600 hover:bg-red-700 text-white px-4 py-2 rounded-lg transition-colors">Logout</a>
                    {% else %}
                        <a href="{{ url_for('login') }}" class="text-white hover:text-blue-200 transition-colors">Login</a>
                        <a href="{{ url_for('register') }}" class="bg-green-600 hover:bg-green-700 text-white px-4 py-2 rounded-lg transition-colors">Register</a>
                    {% endif %}
                </div>
                
                <!-- Mobile menu button -->
                <div class="md:hidden flex items-center">
                    <button id="mobile-menu-button" class="text-white">
                        <i class="fas fa-bars text-xl"></i>
                    </button>
                </div>
            </div>
        </div>
        
        <!-- Mobile menu -->
        <div id="mobile-menu" class="hidden md:hidden bg-blue-700 px-4 py-2">
            <a href="{{ url_for('index') }}" class="block text-white hover:text-blue-200 py-2">Home</a>
            {% if session.user_id %}
                <a href="{{ url_for('dashboard') }}" class="block text-white hover:text-blue-200 py-2">Dashboard</a>
                <a href="{{ url_for('jobs') }}" class="block text-white hover:text-blue-200 py-2">Jobs</a>
                {% if session.user_role == 'student' %}
                    <a href="{{ url_for('my_applications') }}" class="block text-white hover:text-blue-200 py-2">My Applications</a>
                {% endif %}
                <a href="{{ url_for('training_programs') }}" class="block text-white hover:text-blue-200 py-2">Training</a>
                <a href="{{ url_for('profile') }}" class="block text-white hover:text-blue-200 py-2">Profile</a>
                <a href="{{ url_for('logout') }}" class="block text-white hover:text-blue-200 py-2">Logout</a>
            {% else %}
                <a href="{{ url_for('login') }}" class="block text-white hover:text-blue-200 py-2">Login</a>
                <a href="{{ url_for('register') }}" class="block text-white hover:text-blue-200 py-2">Register</a>
            {% endif %}
        </div>
    </nav>

    <!-- Flash Messages -->
    {% with messages = get_flashed_messages(with_categories=true) %}
        {% if messages %}
            <div class="max-w-7xl mx-auto px-4 mt-4">
                {% for category, message in messages %}
                    <div class="alert alert-{{ category }} mb-4 p-4 rounded-lg border-l-4 {% if category == 'error' %}bg-red-50 border-red-500 text-red-700{% elif category == 'success' %}bg-green-50 border-green-500 text-green-700{% elif category == 'warning' %}bg-yellow-50 border-yellow-500 text-yellow-700{% else %}bg-blue-50 border-blue-500 text-blue-700{% endif %}">
                        <i class="fas {% if category == 'error' %}fa-exclamation-circle{% elif category == 'success' %}fa-check-circle{% elif category == 'warning' %}fa-exclamation-triangle{% else %}fa-info-circle{% endif %} mr-2"></i>
                        {{ message }}
                    </div>
                {% endfor %}
            </div>
        {% endif %}
    {% endwith %}

    <!-- Main Content -->
    <main>
        {% block content %}{% endblock %}
    </main>

    <!-- Footer -->
    <footer class="bg-gray-800 text-white mt-12">
        <div class="max-w-7xl mx-auto px-4 py-8">
            <div class="grid grid-cols-1 md:grid-cols-3 gap-8">
                <div>
                    <h3 class="font-bold text-lg mb-4">NIET Greater Noida</h3>
                    <p class="text-gray-300 text-sm">Master of Computer Applications (MCA)</p>
                    <p class="text-gray-300 text-sm">Affiliated to AKTU, Approved by AICTE</p>
                </div>
                <div>
                    <h3 class="font-bold text-lg mb-4">Quick Links</h3>
                    <ul class="space-y-2 text-sm">
                        <li><a href="{{ url_for('jobs') }}" class="text-gray-300 hover:text-white">Job Opportunities</a></li>
                        <li><a href="{{ url_for('training_programs') }}" class="text-gray-300 hover:text-white">Training Programs</a></li>
                        <li><a href="#" class="text-gray-300 hover:text-white">Contact Placement Cell</a></li>
                    </ul>
                </div>
                <div>
                    <h3 class="font-bold text-lg mb-4">Contact Info</h3>
                    <p class="text-gray-300 text-sm">Email: placement@niet.co.in</p>
                    <p class="text-gray-300 text-sm">Phone: +91-120-2323801</p>
                    <p class="text-gray-300 text-sm">Greater Noida, UP</p>
                </div>
            </div>
            <div class="border-t border-gray-700 mt-8 pt-8 text-center text-sm text-gray-400">
                <p>&copy; 2025 NIET MCA Placement Portal. All rights reserved.</p>
            </div>
        </div>
    </footer>

    <script>
        // Mobile menu toggle
        document.getElementById('mobile-menu-button').addEventListener('click', function() {
            const menu = document.getElementById('mobile-menu');
            menu.classList.toggle('hidden');
        });
        
        // Auto-hide flash messages after 5 seconds
        setTimeout(function() {
            const alerts = document.querySelectorAll('.alert');
            alerts.forEach(function(alert) {
                alert.style.transition = 'opacity 0.5s';
                alert.style.opacity = '0';
                setTimeout(function() {
                    alert.remove();
                }, 500);
            });
        }, 5000);
    </script>
</body>
</html>'''

def create_templates():
    """Create all HTML templates"""
    os.makedirs('templates', exist_ok=True)
    
    # Base template
    with open('templates/base.html', 'w') as f:
        f.write(BASE_TEMPLATE)
    
    # Index template
    index_template = '''{% extends "base.html" %}

{% block content %}
<!-- Hero Section -->
<section class="bg-gradient-to-r from-blue-800 to-blue-600 text-white py-20">
    <div class="max-w-7xl mx-auto px-4 text-center">
        <h1 class="text-4xl md:text-6xl font-bold mb-6">NIET MCA Placement Portal</h1>
        <p class="text-xl md:text-2xl mb-8 text-blue-100">Connecting MCA Students with Top Employers</p>
        <div class="flex flex-col sm:flex-row gap-4 justify-center">
            {% if not session.user_id %}
                <a href="{{ url_for('register') }}" class="bg-green-600 hover:bg-green-700 text-white px-8 py-3 rounded-lg text-lg font-semibold transition-colors">
                    <i class="fas fa-user-plus mr-2"></i>Register Now
                </a>
                <a href="{{ url_for('login') }}" class="bg-transparent border-2 border-white hover:bg-white hover:text-blue-800 text-white px-8 py-3 rounded-lg text-lg font-semibold transition-colors">
                    <i class="fas fa-sign-in-alt mr-2"></i>Login
                </a>
            {% else %}
                <a href="{{ url_for('dashboard') }}" class="bg-green-600 hover:bg-green-700 text-white px-8 py-3 rounded-lg text-lg font-semibold transition-colors">
                    <i class="fas fa-tachometer-alt mr-2"></i>Go to Dashboard
                </a>
            {% endif %}
        </div>
    </div>
</section>

<!-- Stats Section -->
<section class="py-12 bg-white">
    <div class="max-w-7xl mx-auto px-4">
        <div class="grid grid-cols-2 md:grid-cols-4 gap-8 text-center">
            <div class="p-6">
                <div class="text-4xl font-bold text-blue-800 mb-2">{{ stats.total_students }}</div>
                <div class="text-gray-600">MCA Students</div>
            </div>
            <div class="p-6">
                <div class="text-4xl font-bold text-green-600 mb-2">{{ stats.total_companies }}</div>
                <div class="text-gray-600">Partner Companies</div>
            </div>
            <div class="p-6">
                <div class="text-4xl font-bold text-purple-600 mb-2">{{ stats.active_jobs }}</div>
                <div class="text-gray-600">Active Jobs</div>
            </div>
            <div class="p-6">
                <div class="text-4xl font-bold text-orange-600 mb-2">{{ stats.total_applications }}</div>
                <div class="text-gray-600">Applications</div>
            </div>
        </div>
    </div>
</section>

<!-- About NIET MCA Section -->
<section class="py-16 bg-gray-50">
    <div class="max-w-7xl mx-auto px-4">
        <div class="text-center mb-12">
            <h2 class="text-3xl md:text-4xl font-bold text-gray-800 mb-4">About NIET MCA Program</h2>
            <p class="text-xl text-gray-600 max-w-3xl mx-auto">A comprehensive 2-year Master's program designed to create industry-ready IT professionals</p>
        </div>
        
        <div class="grid md:grid-cols-3 gap-8">
            <div class="bg-white p-6 rounded-lg shadow-md">
                <div class="w-16 h-16 bg-blue-100 rounded-lg flex items-center justify-center mb-4">
                    <i class="fas fa-graduation-cap text-blue-600 text-2xl"></i>
                </div>
                <h3 class="text-xl font-semibold mb-3">Academic Excellence</h3>
                <p class="text-gray-600">AKTU affiliated, AICTE approved program with industry-aligned curriculum</p>
            </div>
            
            <div class="bg-white p-6 rounded-lg shadow-md">
                <div class="w-16 h-16 bg-green-100 rounded-lg flex items-center justify-center mb-4">
                    <i class="fas fa-briefcase text-green-600 text-2xl"></i>
                </div>
                <h3 class="text-xl font-semibold mb-3">Strong Placement Record</h3>
                <p class="text-gray-600">114+ partner organizations with excellent placement opportunities</p>
            </div>
            
            <div class="bg-white p-6 rounded-lg shadow-md">
                <div class="w-16 h-16 bg-purple-100 rounded-lg flex items-center justify-center mb-4">
                    <i class="fas fa-laptop-code text-purple-600 text-2xl"></i>
                </div>
                <h3 class="text-xl font-semibold mb-3">Research & Innovation</h3>
                <p class="text-gray-600">Focus on projects, publications, and cutting-edge technology</p>
            </div>
        </div>
    </div>
</section>

<!-- Recent Announcements -->
{% if announcements %}
<section class="py-16 bg-white">
    <div class="max-w-7xl mx-auto px-4">
        <h2 class="text-3xl font-bold text-center mb-12 text-gray-800">Latest Announcements</h2>
        <div class="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
            {% for announcement in announcements %}
            <div class="bg-gray-50 p-6 rounded-lg border-l-4 {% if announcement.priority == 'high' %}border-red-500{% elif announcement.priority == 'medium' %}border-yellow-500{% else %}border-blue-500{% endif %}">
                <div class="flex items-center mb-2">
                    <span class="px-2 py-1 text-xs font-semibold rounded {% if announcement.priority == 'high' %}bg-red-100 text-red-800{% elif announcement.priority == 'medium' %}bg-yellow-100 text-yellow-800{% else %}bg-blue-100 text-blue-800{% endif %}">
                        {{ announcement.priority.title() }} Priority
                    </span>
                    <span class="text-gray-500 text-sm ml-auto">{{ announcement.created_at.strftime('%b %d') }}</span>
                </div>
                <h3 class="font-semibold text-lg mb-2">{{ announcement.title }}</h3>
                <p class="text-gray-600 text-sm">{{ announcement.content[:100] }}{% if announcement.content|length > 100 %}...{% endif %}</p>
            </div>
            {% endfor %}
        </div>
    </div>
</section>
{% endif %}

<!-- How it Works -->
<section class="py-16 bg-blue-50">
    <div class="max-w-7xl mx-auto px-4">
        <h2 class="text-3xl font-bold text-center mb-12 text-gray-800">How It Works</h2>
        <div class="grid md:grid-cols-3 gap-8">
            <div class="text-center">
                <div class="w-20 h-20 bg-blue-600 rounded-full flex items-center justify-center mx-auto mb-4">
                    <span class="text-white font-bold text-2xl">1</span>
                </div>
                <h3 class="text-xl font-semibold mb-3">Create Profile</h3>
                <p class="text-gray-600">Students create detailed profiles with skills, projects, and resume</p>
            </div>
            
            <div class="text-center">
                <div class="w-20 h-20 bg-green-600 rounded-full flex items-center justify-center mx-auto mb-4">
                    <span class="text-white font-bold text-2xl">2</span>
                </div>
                <h3 class="text-xl font-semibold mb-3">Browse & Apply</h3>
                <p class="text-gray-600">Explore job opportunities from top companies and apply directly</p>
            </div>
            
            <div class="text-center">
                <div class="w-20 h-20 bg-purple-600 rounded-full flex items-center justify-center mx-auto mb-4">
                    <span class="text-white font-bold text-2xl">3</span>
                </div>
                <h3 class="text-xl font-semibold mb-3">Get Placed</h3>
                <p class="text-gray-600">Track applications and get placed in your dream company</p>
            </div>
        </div>
    </div>
</section>
{% endblock %}'''
    
    with open('templates/index.html', 'w') as f:
        f.write(index_template)
    
    print("Templates created successfully!")

if __name__ == '__main__':
    create_templates()
    
    with app.app_context():
        init_db()
    
    print("NIET MCA Placement Portal is starting...")
    print("Admin Login: admin@niet.co.in / admin123")
    print("Student Login: aarav@student.niet.co.in / student123")
    print("Company Login: hr@techcorp.com / company123")
    
    # Run the application
    app.run(host='0.0.0.0', port=5000, debug=False)