import os
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

# Load environment variables from a .env file if present (helpful for local development)
load_dotenv()

# FIXED: Imported db and User alongside Chapter and Comment
from models import db, Chapter, Comment, User

app = Flask(__name__)

# Configuration via environment variables (safe for publishing the repo)
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///story.db')
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-default-key')
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB image limit

# Ensure directory structures are physically present
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize DB
db.init_app(app)

# --- HOME / READER ROUTE ---
@app.route('/')
def home():
    # Show chapters in chronological order (1, 2, 3)
    chapters = Chapter.query.order_by(Chapter.timestamp.asc()).all()
    return render_template('reader.html', chapters=chapters)

# --- LOGIN ROUTE (Foolproof Session Tracking) ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password_hash, password):
            session['logged_in'] = True
            session['username'] = username
            return redirect(url_for('admin'))
        else:
            return render_template('login.html', error="Invalid author credentials.")

    return render_template('login.html')

# --- LOGOUT ROUTE ---
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

# --- PRIVATE WRITING DESK (Session Guarded) ---
@app.route('/admin', methods=['GET', 'POST'])
def admin():
    # If not explicitly authenticated in this session, block access instantly
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        title = request.form.get('title')
        content = request.form.get('content')
        filename = None

        # Process the local device picture upload
        file = request.files.get('image_file')
        if file and file.filename != '':
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        new_chapter = Chapter(title=title, content=content, image_filename=filename)
        db.session.add(new_chapter)
        db.session.commit()
        return redirect(url_for('home'))

    return render_template('admin.html')

# --- SYSTEM FORCE-INITIALIZATION ---
with app.app_context():
    db.create_all()

    # Read initial admin credentials from environment variables (do NOT hardcode secrets)
    target_username = os.environ.get('ADMIN_USER', 'Immanuel')
    target_password = os.environ.get('ADMIN_PASS', 'change-me')

    user = User.query.filter_by(username=target_username).first()
    hashed_pw = generate_password_hash(target_password, method='pbkdf2:sha256')

    if not user:
        new_admin = User(username=target_username, password_hash=hashed_pw)
        db.session.add(new_admin)
    else:
        user.password_hash = hashed_pw  # Syncs password if you changed it via env

    db.session.commit()

@app.route('/react/<int:chapter_id>/<string:reaction_type>', methods=['POST'])
def react(chapter_id, reaction_type):
    chapter = Chapter.query.get_or_404(chapter_id)

    # Get the action from the frontend ('add' or 'subtract')
    data = request.get_json() or {}
    action = data.get('action', 'add')

    modifier = 1 if action == 'add' else -1

    if reaction_type == 'insightful':
        # max(0, ...) ensures the count never drops below 0
        chapter.insightful_count = max(0, chapter.insightful_count + modifier)
    elif reaction_type == 'moved':
        chapter.moved_count = max(0, chapter.moved_count + modifier)

    db.session.commit()

    return {
        'insightful': chapter.insightful_count,
        'moved': chapter.moved_count
    }

@app.route('/chapter/<int:chapter_id>/comment', methods=['POST'])
def add_comment(chapter_id):
    author = request.form.get('author_name').strip() or "Anonymous"
    comment_text = request.form.get('comment_text').strip()

    if comment_text:
        new_comment = Comment(
            chapter_id=chapter_id,
            author_name=author,
            text=comment_text
        )
        db.session.add(new_comment)
        db.session.commit()

    return redirect(url_for('home'))

if __name__ == '__main__':
    # In production you should run under Gunicorn (Procfile included). This block
    # lets you run the app locally for development. Use FLASK_DEBUG=true to enable debug mode.
    host = os.environ.get('HOST', '0.0.0.0')
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    app.run(host=host, port=port, debug=debug)
