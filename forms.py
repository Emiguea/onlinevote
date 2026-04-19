from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, TextAreaField, SelectField, \
    BooleanField, DateTimeField, SubmitField, FieldList, FormField, HiddenField
from wtforms.validators import DataRequired, Length, Optional, ValidationError
from datetime import datetime

class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(max=80)])
    password = PasswordField('密码', validators=[DataRequired()])
    submit = SubmitField('登录')

class OptionForm(FlaskForm):
    class Meta:
        csrf = False
    content = StringField('选项内容', validators=[DataRequired(), Length(min=1, max=200)])

def validate_options(form, field):
    valid_options = []
    for option_form in field:
        content = option_form.content.data
        if content and content.strip():
            if content.strip() not in valid_options:
                valid_options.append(content.strip())
    
    if len(valid_options) < 2:
        raise ValidationError('至少需要2个有效的选项内容')
    
    for option_form in field:
        content = option_form.content.data
        if content and content.strip() and valid_options.count(content.strip()) > 1:
            raise ValidationError('选项内容不能重复')

class CreateVoteForm(FlaskForm):
    title = StringField('投票标题', validators=[DataRequired(), Length(min=1, max=200)])
    description = TextAreaField('描述', validators=[Optional(), Length(max=1000)])
    vote_type = SelectField('投票类型', choices=[('single', '单选'), ('multiple', '多选')], default='single')
    is_active = BooleanField('立即启用', default=True)
    show_results = BooleanField('显示投票结果', default=True)
    is_anonymous = BooleanField('不记名投票', default=False)
    start_time = DateTimeField('开始时间', format='%Y-%m-%dT%H:%M', validators=[Optional()])
    end_time = DateTimeField('结束时间', format='%Y-%m-%dT%H:%M', validators=[Optional()])
    options = FieldList(FormField(OptionForm), min_entries=2, validators=[validate_options], label='投票选项')
    submit = SubmitField('创建投票')

class EditVoteForm(FlaskForm):
    title = StringField('投票标题', validators=[DataRequired(), Length(max=200)])
    description = TextAreaField('描述', validators=[Optional(), Length(max=1000)])
    vote_type = SelectField('投票类型', choices=[('single', '单选'), ('multiple', '多选')])
    is_active = BooleanField('启用投票', default=True)
    show_results = BooleanField('显示投票结果', default=True)
    is_anonymous = BooleanField('不记名投票', default=False)
    start_time = DateTimeField('开始时间', format='%Y-%m-%dT%H:%M', validators=[Optional()])
    end_time = DateTimeField('结束时间', format='%Y-%m-%dT%H:%M', validators=[Optional()])
    submit = SubmitField('保存修改')

class VoteForm(FlaskForm):
    captcha = StringField('验证码', validators=[DataRequired()])
    submit = SubmitField('提交投票')
