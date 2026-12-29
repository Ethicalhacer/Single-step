import os
import uuid
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

load_dotenv()

from models import db, Chapter, Comment, User

app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///story.db')
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-default-key')
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
db.init_app(app)


@app.route('/')
def home():
    chapters = Chapter.query.order_by(Chapter.timestamp.asc()).all()
    return render_template('reader.html', chapters=chapters)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''

        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session['logged_in'] = True
            session['username'] = username
            return redirect(url_for('admin'))
        return render_template('login.html', error="Invalid author credentials.")

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


@app.route('/admin', methods=['GET', 'POST'])
def admin():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if request.method == 'POST':
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip()
        filename = None

        file = request.files.get('image_file')
        if file and file.filename:
            safe_name = secure_filename(file.filename)
            if safe_name:
                filename = f"{uuid.uuid4().hex[:12]}_{safe_name}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

        new_chapter = Chapter(title=title, content=content, image_filename=filename)
        db.session.add(new_chapter)
        db.session.commit()
        return redirect(url_for('home'))

    return render_template('admin.html')


with app.app_context():
    db.create_all()

    target_username = os.environ.get('ADMIN_USER', 'Immanuel')
    target_password = os.environ.get('ADMIN_PASS')

    user = User.query.filter_by(username=target_username).first()
    if not user and target_password:
        hashed_pw = generate_password_hash(target_password, method='pbkdf2:sha256')
        db.session.add(User(username=target_username, password_hash=hashed_pw))
        db.session.commit()
    elif user and os.environ.get('SYNC_ADMIN_PASS', 'false').lower() == 'true' and target_password:
        user.password_hash = generate_password_hash(target_password, method='pbkdf2:sha256')
        db.session.commit()


@app.route('/react/<int:chapter_id>/<string:reaction_type>', methods=['POST'])
def react(chapter_id, reaction_type):
    chapter = Chapter.query.get_or_404(chapter_id)
    data = request.get_json() or {}
    action = data.get('action', 'add')
    modifier = 1 if action == 'add' else -1

    if reaction_type == 'insightful':
        chapter.insightful_count = max(0, (chapter.insightful_count or 0) + modifier)
    elif reaction_type == 'moved':
        chapter.moved_count = max(0, (chapter.moved_count or 0) + modifier)

    db.session.commit()
    return {
        'insightful': chapter.insightful_count or 0,
        'moved': chapter.moved_count or 0
    }


@app.route('/chapter/<int:chapter_id>/comment', methods=['POST'])
def add_comment(chapter_id):
    Chapter.query.get_or_404(chapter_id)
    author = (request.form.get('author_name') or '').strip() or "Anonymous"
    comment_text = (request.form.get('comment_text') or '').strip()

    if comment_text:
        new_comment = Comment(
            chapter_id=chapter_id,
            author_name=author,
            text=comment_text
        )
        db.session.add(new_comment)
        db.session.commit()

    return redirect(url_for('home'))

@app.route('/health')
def health():
    return {"status": "ok"}, 200

if __name__ == '__main__':
    host = os.environ.get('HOST', '0.0.0.0')
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_DEBUG', 'false').lower() == 'true'
    app.run(host=host, port=port, debug=debug)
