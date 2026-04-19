import random
import string
from datetime import datetime
from functools import wraps
from io import BytesIO

from flask import Flask, render_template, redirect, url_for, flash, request, session, make_response
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf import FlaskForm
from wtforms import SelectMultipleField, widgets, SelectField, PasswordField, RadioField

class MultiCheckboxField(SelectMultipleField):
    widget = widgets.ListWidget(prefix_label=False)
    option_widget = widgets.CheckboxInput()
    
    def __iter__(self):
        opts = dict(widget=self.option_widget, _name=self.name, _form=None, _meta=self.meta)
        for i, (value, label, selected) in enumerate(self.iter_choices()):
            opts['_index'] = i
            if hasattr(self, 'gettext'):
                opts['gettext'] = self.gettext
            if hasattr(self, 'ngettext'):
                opts['ngettext'] = self.ngettext
            opt = self._Option(label=label, id='%s-%d' % (self.id, i), **opts)
            opt.process(None, value)
            opt.checked = selected
            yield opt

from config import Config
from extensions import db, login_manager

try:
    from captcha.image import ImageCaptcha
    CAPTCHA_AVAILABLE = True
except ImportError:
    CAPTCHA_AVAILABLE = False

import models
import forms

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = '请先登录以访问此页面'

@login_manager.user_loader
def load_user(user_id):
    return models.Admin.query.get(int(user_id))

def generate_captcha_text(length=4):
    characters = string.ascii_uppercase + string.digits
    return ''.join(random.choice(characters) for _ in range(length))

def generate_captcha_image(text):
    if not CAPTCHA_AVAILABLE:
        return None
    image = ImageCaptcha(width=150, height=60)
    buffer = BytesIO()
    image.write(text, buffer)
    buffer.seek(0)
    return buffer

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('请先登录', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def check_already_voted(topic_id, ip_address, is_anonymous=False):
    from models import VoteRecord
    
    if is_anonymous:
        voted_topics = session.get('voted_topics', [])
        return topic_id in voted_topics
    else:
        count = VoteRecord.query.filter_by(
            topic_id=topic_id,
            ip_address=ip_address
        ).count()
        return count >= app.config.get('VOTE_LIMIT_PER_IP', 1)

def check_vote_expired(topic):
    now = datetime.utcnow()
    if topic.start_time and now < topic.start_time:
        return True
    if topic.end_time and now > topic.end_time:
        return True
    return not topic.is_active

def check_vote_not_started(topic):
    now = datetime.utcnow()
    if topic.start_time and now < topic.start_time:
        return True
    return False

@app.route('/')
def index():
    from models import VoteTopic
    now = datetime.utcnow()
    
    active_topics = VoteTopic.query.filter_by(is_active=True).filter(
        (VoteTopic.start_time == None) | (VoteTopic.start_time <= now)
    ).filter(
        (VoteTopic.end_time == None) | (VoteTopic.end_time > now)
    ).order_by(VoteTopic.created_at.desc()).all()
    
    upcoming_topics = VoteTopic.query.filter_by(is_active=True).filter(
        VoteTopic.start_time > now
    ).order_by(VoteTopic.start_time.asc()).all()
    
    expiring_soon_topics = VoteTopic.query.filter_by(is_active=True).filter(
        VoteTopic.end_time != None,
        VoteTopic.end_time > now,
        VoteTopic.end_time <= db.func.datetime(now, '+1 hours')
    ).order_by(VoteTopic.end_time.asc()).all()
    
    expired_topics = VoteTopic.query.filter(
        db.or_(
            VoteTopic.is_active == False,
            VoteTopic.end_time <= now
        )
    ).order_by(VoteTopic.created_at.desc()).limit(5).all()
    
    return render_template('index.html', 
                         topics=active_topics, 
                         upcoming_topics=upcoming_topics,
                         expiring_soon_topics=expiring_soon_topics,
                         expired_topics=expired_topics)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('admin_dashboard'))
    
    form = forms.LoginForm()
    if form.validate_on_submit():
        admin = models.Admin.query.filter_by(username=form.username.data).first()
        if admin and check_password_hash(admin.password_hash, form.password.data):
            login_user(admin)
            flash('登录成功！', 'success')
            next_page = request.args.get('next')
            return redirect(next_page or url_for('admin_dashboard'))
        flash('用户名或密码错误', 'danger')
    
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('已成功退出登录', 'info')
    return redirect(url_for('index'))

@app.route('/vote/<int:topic_id>', methods=['GET', 'POST'])
def vote(topic_id):
    from models import VoteTopic, VoteOption, VoteRecord
    
    topic = VoteTopic.query.get_or_404(topic_id)
    options = topic.options.order_by(VoteOption.id).all()
    
    if check_vote_not_started(topic):
        flash('该投票尚未开始，请等待开始时间', 'warning')
        return redirect(url_for('index'))
    
    if check_vote_expired(topic):
        flash('该投票已过期或未启用', 'warning')
        return redirect(url_for('index'))
    
    ip_address = request.remote_addr
    if check_already_voted(topic_id, ip_address, topic.is_anonymous):
        flash('您已经投过票了', 'warning')
        return redirect(url_for('vote_results', topic_id=topic_id))
    
    class DynamicVoteForm(forms.VoteForm):
        pass
    
    if topic.vote_type == 'single':
        setattr(DynamicVoteForm, 'option', RadioField(
            '选择选项',
            choices=[(opt.id, opt.content) for opt in options],
            validators=[forms.DataRequired()],
            coerce=int
        ))
    else:
        setattr(DynamicVoteForm, 'options', MultiCheckboxField(
            '选择选项（可多选）',
            choices=[(opt.id, opt.content) for opt in options],
            validators=[forms.DataRequired()],
            coerce=int
        ))
    
    form = DynamicVoteForm()
    
    if form.validate_on_submit():
        if app.config.get('CAPTCHA_ENABLED', True):
            captcha_input = form.captcha.data.upper()
            session_captcha = session.get('captcha_text', '').upper()
            
            if not session_captcha or captcha_input != session_captcha:
                flash('验证码错误，请重试', 'danger')
                session.pop('captcha_text', None)
                return redirect(url_for('vote', topic_id=topic_id))
            
            session.pop('captcha_text', None)
        
        try:
            db.session.begin_nested()
            
            if topic.vote_type == 'single':
                option_id = form.option.data
                option = VoteOption.query.get(option_id)
                if option and option.topic_id == topic_id:
                    option.vote_count += 1
                    if topic.is_anonymous:
                        record = VoteRecord(
                            topic_id=topic_id,
                            option_id=option_id,
                            ip_address='',
                            user_agent=''
                        )
                    else:
                        record = VoteRecord(
                            topic_id=topic_id,
                            option_id=option_id,
                            ip_address=ip_address,
                            user_agent=request.user_agent.string
                        )
                    db.session.add(record)
            else:
                selected_options = form.options.data
                if not selected_options:
                    flash('请至少选择一个选项', 'warning')
                    return redirect(url_for('vote', topic_id=topic_id))
                
                for option_id in selected_options:
                    option = VoteOption.query.get(option_id)
                    if option and option.topic_id == topic_id:
                        option.vote_count += 1
                        if topic.is_anonymous:
                            record = VoteRecord(
                                topic_id=topic_id,
                                option_id=option_id,
                                ip_address='',
                                user_agent=''
                            )
                        else:
                            record = VoteRecord(
                                topic_id=topic_id,
                                option_id=option_id,
                                ip_address=ip_address,
                                user_agent=request.user_agent.string
                            )
                        db.session.add(record)
            
            db.session.commit()
            
            if topic.is_anonymous:
                voted_topics = session.get('voted_topics', [])
                if topic_id not in voted_topics:
                    voted_topics.append(topic_id)
                    session['voted_topics'] = voted_topics
            
            flash('投票成功！感谢您的参与', 'success')
            return redirect(url_for('vote_results', topic_id=topic_id))
            
        except Exception as e:
            db.session.rollback()
            flash('投票失败，请稍后重试', 'danger')
            app.logger.error(f'Voting error: {str(e)}')
            return redirect(url_for('vote', topic_id=topic_id))
    
    return render_template('vote.html', topic=topic, options=options, form=form)

@app.route('/vote/<int:topic_id>/results')
def vote_results(topic_id):
    from models import VoteTopic, VoteOption
    
    topic = VoteTopic.query.get_or_404(topic_id)
    
    if not topic.show_results and not current_user.is_authenticated:
        flash('投票结果暂不公开', 'warning')
        return redirect(url_for('index'))
    
    options = topic.options.order_by(VoteOption.vote_count.desc()).all()
    total_votes = sum(opt.vote_count for opt in options)
    
    return render_template('results.html', topic=topic, options=options, total_votes=total_votes)

@app.route('/captcha')
def captcha():
    if not CAPTCHA_AVAILABLE:
        return 'Captcha library not installed', 500
    
    text = generate_captcha_text(4)
    session['captcha_text'] = text
    
    image_buffer = generate_captcha_image(text)
    if image_buffer is None:
        return 'Captcha generation failed', 500
    
    response = make_response(image_buffer.getvalue())
    response.headers['Content-Type'] = 'image/png'
    response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return response

@app.route('/admin')
@admin_required
def admin_dashboard():
    from models import VoteTopic, VoteRecord
    
    total_topics = VoteTopic.query.count()
    active_topics = VoteTopic.query.filter_by(is_active=True).count()
    total_votes = VoteRecord.query.count()
    
    recent_topics = VoteTopic.query.order_by(VoteTopic.created_at.desc()).limit(5).all()
    
    return render_template('admin/dashboard.html', 
                         total_topics=total_topics,
                         active_topics=active_topics,
                         total_votes=total_votes,
                         recent_topics=recent_topics)

@app.route('/admin/topics')
@admin_required
def admin_topics():
    from models import VoteTopic
    
    topics = VoteTopic.query.order_by(VoteTopic.created_at.desc()).all()
    return render_template('admin/topics.html', topics=topics)

@app.route('/admin/topic/create', methods=['GET', 'POST'])
@admin_required
def create_topic():
    form = forms.CreateVoteForm()
    
    if request.method == 'POST' and 'add_option' in request.form:
        form.options.append_entry()
        return render_template('admin/create_topic.html', form=form)
    
    if form.validate_on_submit():
        from models import VoteTopic, VoteOption
        
        if form.start_time.data and form.end_time.data and form.start_time.data >= form.end_time.data:
            flash('开始时间必须早于结束时间', 'danger')
            return render_template('admin/create_topic.html', form=form)
        
        valid_options = []
        for option_form in form.options:
            if option_form.content.data and option_form.content.data.strip():
                content = option_form.content.data.strip()
                if content not in valid_options:
                    valid_options.append(content)
        
        if len(valid_options) < 2:
            flash('至少需要2个有效的选项内容', 'danger')
            return render_template('admin/create_topic.html', form=form)
        
        topic = VoteTopic(
            title=form.title.data.strip() if form.title.data else '',
            description=form.description.data.strip() if form.description.data else '',
            vote_type=form.vote_type.data,
            is_active=form.is_active.data,
            show_results=form.show_results.data,
            is_anonymous=form.is_anonymous.data,
            start_time=form.start_time.data,
            end_time=form.end_time.data
        )
        db.session.add(topic)
        db.session.flush()
        
        for content in valid_options:
            option = VoteOption(
                topic_id=topic.id,
                content=content
            )
            db.session.add(option)
        
        db.session.commit()
        flash('投票主题创建成功！', 'success')
        return redirect(url_for('admin_topics'))
    
    return render_template('admin/create_topic.html', form=form)

@app.route('/admin/topic/<int:topic_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_topic(topic_id):
    from models import VoteTopic
    
    topic = VoteTopic.query.get_or_404(topic_id)
    form = forms.EditVoteForm(obj=topic)
    
    if form.validate_on_submit():
        if form.start_time.data and form.end_time.data and form.start_time.data >= form.end_time.data:
            flash('开始时间必须早于结束时间', 'danger')
            return render_template('admin/edit_topic.html', form=form, topic=topic)
        
        topic.title = form.title.data
        topic.description = form.description.data
        topic.vote_type = form.vote_type.data
        topic.is_active = form.is_active.data
        topic.show_results = form.show_results.data
        topic.is_anonymous = form.is_anonymous.data
        topic.start_time = form.start_time.data
        topic.end_time = form.end_time.data
        
        db.session.commit()
        flash('投票主题更新成功！', 'success')
        return redirect(url_for('admin_topics'))
    
    return render_template('admin/edit_topic.html', form=form, topic=topic)

@app.route('/admin/topic/<int:topic_id>/delete', methods=['POST'])
@admin_required
def delete_topic(topic_id):
    from models import VoteTopic
    
    topic = VoteTopic.query.get_or_404(topic_id)
    db.session.delete(topic)
    db.session.commit()
    flash('投票主题已删除', 'info')
    return redirect(url_for('admin_topics'))

@app.route('/admin/topic/<int:topic_id>/options')
@admin_required
def manage_options(topic_id):
    from models import VoteTopic, VoteOption
    
    topic = VoteTopic.query.get_or_404(topic_id)
    options = topic.options.order_by(VoteOption.id).all()
    
    return render_template('admin/options.html', topic=topic, options=options)

@app.route('/admin/topic/<int:topic_id>/option/add', methods=['POST'])
@admin_required
def add_option(topic_id):
    from models import VoteTopic, VoteOption
    
    topic = VoteTopic.query.get_or_404(topic_id)
    content = request.form.get('content', '').strip()
    
    if content:
        option = VoteOption(topic_id=topic_id, content=content)
        db.session.add(option)
        db.session.commit()
        flash('选项添加成功', 'success')
    else:
        flash('选项内容不能为空', 'danger')
    
    return redirect(url_for('manage_options', topic_id=topic_id))

@app.route('/admin/option/<int:option_id>/edit', methods=['POST'])
@admin_required
def edit_option(option_id):
    from models import VoteOption
    
    option = VoteOption.query.get_or_404(option_id)
    content = request.form.get('content', '').strip()
    
    if content:
        option.content = content
        db.session.commit()
        flash('选项更新成功', 'success')
    else:
        flash('选项内容不能为空', 'danger')
    
    return redirect(url_for('manage_options', topic_id=option.topic_id))

@app.route('/admin/option/<int:option_id>/delete', methods=['POST'])
@admin_required
def delete_option(option_id):
    from models import VoteOption
    
    option = VoteOption.query.get_or_404(option_id)
    topic_id = option.topic_id
    db.session.delete(option)
    db.session.commit()
    flash('选项已删除', 'info')
    
    return redirect(url_for('manage_options', topic_id=topic_id))

@app.route('/admin/change-password', methods=['GET', 'POST'])
@admin_required
def change_password():
    from models import Admin
    
    class ChangePasswordForm(FlaskForm):
        current_password = PasswordField('当前密码', validators=[forms.DataRequired()])
        new_password = PasswordField('新密码', validators=[forms.DataRequired(), forms.Length(min=6)])
        confirm_password = PasswordField('确认新密码', validators=[forms.DataRequired()])
        submit = forms.SubmitField('修改密码')
    
    form = ChangePasswordForm()
    
    if form.validate_on_submit():
        if not check_password_hash(current_user.password_hash, form.current_password.data):
            flash('当前密码错误', 'danger')
            return redirect(url_for('change_password'))
        
        if form.new_password.data != form.confirm_password.data:
            flash('两次输入的新密码不一致', 'danger')
            return redirect(url_for('change_password'))
        
        current_user.password_hash = generate_password_hash(form.new_password.data)
        db.session.commit()
        flash('密码修改成功', 'success')
        return redirect(url_for('admin_dashboard'))
    
    return render_template('admin/change_password.html', form=form)

def init_admin():
    from models import Admin
    
    admin = Admin.query.filter_by(username='admin').first()
    if not admin:
        default_password = app.config.get('FLASK_ADMIN_PASSWORD', 'admin123')
        admin = Admin(
            username='admin',
            password_hash=generate_password_hash(default_password)
        )
        db.session.add(admin)
        db.session.commit()
        print(f'默认管理员已创建: admin / {default_password}')

with app.app_context():
    db.create_all()
    init_admin()

if __name__ == '__main__':
    app.run(debug=True)
