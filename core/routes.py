from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_user, logout_user, login_required, current_user
from .models import User, Season, Match, PlayerSeasonStats, db
from werkzeug.utils import secure_filename
import os
import uuid

main = Blueprint('main', __name__)

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in {'png', 'jpg', 'jpeg', 'gif'}

def save_upload(file, folder):
    if file and allowed_file(file.filename):
        filename = secure_filename(str(uuid.uuid4()) + "_" + file.filename)
        filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], folder, filename)
        
        # Ensure subdirectory exists
        subfolder_path = os.path.join(current_app.config['UPLOAD_FOLDER'], folder)
        if not os.path.exists(subfolder_path):
            os.makedirs(subfolder_path)
            
        file.save(filepath)
        return f"{folder}/{filename}"
    return None

@main.route('/')
def index():
    elite_season = Season.query.filter_by(is_active=True, league_tier='Elite').first()
    pro_season = Season.query.filter_by(is_active=True, league_tier='Pro').first()
    
    elite_standings = []
    if elite_season:
        elite_standings = PlayerSeasonStats.query.filter_by(season_id=elite_season.id)\
                        .order_by(PlayerSeasonStats.points.desc(), PlayerSeasonStats.gd.desc()).all()
        
    pro_standings = []
    if pro_season:
        pro_standings = PlayerSeasonStats.query.filter_by(season_id=pro_season.id)\
                        .order_by(PlayerSeasonStats.points.desc(), PlayerSeasonStats.gd.desc()).all()
        
    return render_template('index.html', 
                          elite_standings=elite_standings, 
                          pro_standings=pro_standings,
                          elite_season=elite_season,
                          pro_season=pro_season)

@main.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('main.dashboard'))
        else:
            flash('Invalid username or password')
    return render_template('login.html')

@main.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        team_name = request.form['team_name']
        phone = request.form['phone']
        
        # Enforce 20-team limit per league (First come first serve to Elite)
        elite_count = User.query.filter_by(role='player', league_tier='Elite').count()
        pro_count = User.query.filter_by(role='player', league_tier='Pro').count()
        
        assigned_tier = 'Elite'
        if elite_count >= 20:
            if pro_count >= 20: 
                flash('Both Elite and Pro leagues are currently full. Please contact admin!')
                return redirect(url_for('main.index'))
            assigned_tier = 'Pro'
            
        if User.query.filter_by(username=username).first():
            flash('Username already exists')
            return redirect(url_for('main.register'))
            
        payment_proof_file = request.files.get('payment_proof')
        payment_proof_path = save_upload(payment_proof_file, 'payments')
        
        user = User(username=username, team_name=team_name, phone_number=phone, 
                    payment_proof=payment_proof_path, league_tier=assigned_tier)
        user.set_password(password)
        
        # First user is admin (for ease of setup)
        if User.query.count() == 0:
            user.role = 'admin'
            user.is_approved = True
            
        db.session.add(user)
        db.session.commit()
        flash('Registration successful! Please wait for admin approval.')
        return redirect(url_for('main.login'))
    return render_template('register.html')

@main.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('main.index'))

@main.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'admin':
        return redirect(url_for('main.admin_panel'))
    
    # Get active season for the user's league tier
    active_season = Season.query.filter_by(is_active=True, league_tier=current_user.league_tier).first()
    my_fixtures = []
    if active_season:
        my_fixtures = Match.query.filter(
            (Match.season_id == active_season.id) & 
            ((Match.home_player_id == current_user.id) | (Match.away_player_id == current_user.id))
        ).all()
        
    stats = PlayerSeasonStats.query.filter_by(user_id=current_user.id, season_id=active_season.id if active_season else None).first()
    
    return render_template('dashboard.html', user=current_user, fixtures=my_fixtures, stats=stats)

@main.route('/admin')
@login_required
def admin_panel():
    if current_user.role != 'admin':
        flash('Unauthorized access')
        return redirect(url_for('main.index'))
    
    pending_players = User.query.filter_by(is_approved=False, role='player').all()
    approved_players = User.query.filter_by(is_approved=True, role='player').all()
    
    elite_season = Season.query.filter_by(is_active=True, league_tier='Elite').first()
    pro_season = Season.query.filter_by(is_active=True, league_tier='Pro').first()
    all_seasons = Season.query.all()
    
    all_matches = []
    if elite_season:
        all_matches.extend(Match.query.filter_by(season_id=elite_season.id).all())
    if pro_season:
        all_matches.extend(Match.query.filter_by(season_id=pro_season.id).all())
        
    # Calculate League Overview Totals
    total_subs = db.session.query(db.func.sum(User.amount_paid)).scalar() or 0.0
    
    return render_template('admin_panel.html', 
                          pending_players=pending_players, 
                          approved_players=approved_players,
                          elite_season=elite_season,
                          pro_season=pro_season,
                          all_seasons=all_seasons,
                          all_matches=all_matches,
                          total_subs=total_subs)

@main.route('/admin/approve_player/<int:user_id>', methods=['POST'])
@login_required
def approve_player(user_id):
    if current_user.role != 'admin':
        return redirect(url_for('main.index'))
    user = User.query.get(user_id)
    if user:
        amount = request.form.get('amount', 0)
        user.amount_paid = float(amount)
        user.is_approved = True
        
        # If there's an active season for this player's tier, initialize stats
        active_season = Season.query.filter_by(is_active=True, league_tier=user.league_tier).first()
        if active_season:
            if not PlayerSeasonStats.query.filter_by(user_id=user.id, season_id=active_season.id).first():
                stats = PlayerSeasonStats(user_id=user.id, season_id=active_season.id)
                db.session.add(stats)
                
        db.session.commit()
        flash(f'Player {user.username} approved for {user.league_tier} and added to standings!')
    return redirect(url_for('main.admin_panel'))

@main.route('/admin/reject_player/<int:user_id>', methods=['POST'])
@login_required
def reject_player(user_id):
    if current_user.role != 'admin':
        return redirect(url_for('main.index'))
    user = User.query.get(user_id)
    if user:
        username = user.username
        db.session.delete(user)
        db.session.commit()
        flash(f'Player {username} has been rejected and removed from the system.')
    return redirect(url_for('main.admin_panel'))

@main.route('/admin/create_season', methods=['POST'])
@login_required
def create_season():
    if current_user.role != 'admin':
        return redirect(url_for('main.index'))
    name = request.form['season_name']
    tier = request.form.get('league_tier', 'Elite')
    
    # Deactivate current season for this tier only
    Season.query.filter_by(league_tier=tier).update({'is_active': False})
    
    new_season = Season(name=name, league_tier=tier, is_active=True)
    db.session.add(new_season)
    db.session.flush() # Get ID for the new season
    
    # Initialize stats for all approved players in THIS tier
    approved_players = User.query.filter_by(is_approved=True, role='player', league_tier=tier).all()
    for p in approved_players:
        stats = PlayerSeasonStats(user_id=p.id, season_id=new_season.id)
        db.session.add(stats)
        
    db.session.commit()
    flash(f'Season {name} ({tier}) created! All approved teams added to standings.')
    return redirect(url_for('main.admin_panel'))

@main.route('/admin/generate_fixtures/<int:season_id>')
@login_required
def generate_fixtures(season_id):
    season = Season.query.get(season_id)
    if not season or current_user.role != 'admin':
        return redirect(url_for('main.index'))
    
    players = User.query.filter_by(is_approved=True, role='player', 
                                  league_tier=season.league_tier, 
                                  is_disqualified=False).all()
    if len(players) < 2:
        flash(f'Not enough active approved players in {season.league_tier} to generate fixtures')
        return redirect(url_for('main.admin_panel'))
    
    import itertools
    pairs = list(itertools.permutations(players, 2))  # Home & Away
    
    for home, away in pairs:
        match = Match(season_id=season_id, home_player_id=home.id, away_player_id=away.id)
        db.session.add(match)
        
        # Initialize stats if not exist
        for p in [home, away]:
            if not PlayerSeasonStats.query.filter_by(user_id=p.id, season_id=season_id).first():
                stats = PlayerSeasonStats(user_id=p.id, season_id=season_id)
                db.session.add(stats)
                
    db.session.commit()
    flash(f'Generated {len(pairs)} fixtures (Home & Away)!')
    return redirect(url_for('main.admin_panel'))

@main.route('/admin/update_match_details/<int:match_id>', methods=['POST'])
@login_required
def update_match_details(match_id):
    if current_user.role != 'admin':
        return redirect(url_for('main.index'))
    
    match = Match.query.get(match_id)
    if not match:
        return redirect(url_for('main.admin_panel'))
    
    # Handle Date
    date_str = request.form.get('match_date')
    if date_str:
        from datetime import datetime
        match.match_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        
    # Handle Scores
    home_score = request.form.get('home_score')
    away_score = request.form.get('away_score')
    
    if home_score is not None and away_score is not None and home_score != "" and away_score != "":
        # If match was already played, we need to REVERT the old stats first before applying new ones
        if match.played:
            revert_match_stats(match)
            
        match.home_score = int(home_score)
        match.away_score = int(away_score)
        match.played = True
        match.is_verified = True
        
        apply_match_stats(match)
        flash(f'Match updated: {match.home_player.team_name} {match.home_score} - {match.away_score} {match.away_player.team_name}')
    else:
        flash('Match date scheduled!')
        
    db.session.commit()
    return redirect(url_for('main.admin_panel'))

@main.route('/admin/relegate_and_promote', methods=['POST'])
@login_required
def relegate_and_promote():
    if current_user.role != 'admin':
        return redirect(url_for('main.index'))
        
    elite_season = Season.query.filter_by(is_active=True, league_tier='Elite').first()
    pro_season = Season.query.filter_by(is_active=True, league_tier='Pro').first()
    
    if not elite_season or not pro_season:
        flash('Both Elite and Pro seasons must be active to perform relegation/promotion.')
        return redirect(url_for('main.admin_panel'))
        
    # Get Standings
    elite_standings = PlayerSeasonStats.query.filter_by(season_id=elite_season.id)\
                    .order_by(PlayerSeasonStats.points.desc(), PlayerSeasonStats.gd.desc()).all()
    pro_standings = PlayerSeasonStats.query.filter_by(season_id=pro_season.id)\
                    .order_by(PlayerSeasonStats.points.desc(), PlayerSeasonStats.gd.desc()).all()
                    
    # Elite Relegation (Bottom 3: 18, 19, 20)
    # Positions 18, 19, 20 are at index 17, 18, 19
    relegated = elite_standings[17:20]
    for stat in relegated:
        stat.player.league_tier = 'Pro'
        
    # Pro Promotion (Top 3: 1, 2, 3)
    # Positions 1, 2, 3 are at index 0, 1, 2
    promoted = pro_standings[0:3]
    for stat in promoted:
        stat.player.league_tier = 'Elite'
        
    # List teams for play-offs (4, 5 Pro vs 16, 17 Elite)
    # Admin must swap these manually after play-off results
    pro_po = pro_standings[3:5] if len(pro_standings) >= 5 else []
    elite_po = elite_standings[15:17] if len(elite_standings) >= 17 else []
    
    po_msg = "Play-offs: "
    if pro_po and elite_po:
        po_msg += f"{[t.player.team_name for t in pro_po]} vs {[t.player.team_name for t in elite_po]}"
    else:
        po_msg += "Not enough teams for play-offs yet."
    
    db.session.commit()
    flash('Automatic Promotion/Relegation applied! ' + po_msg)
    return redirect(url_for('main.admin_panel'))

@main.route('/admin/disqualify_player/<int:user_id>', methods=['POST'])
@login_required
def disqualify_player(user_id):
    if current_user.role != 'admin':
        return redirect(url_for('main.index'))
    user = User.query.get(user_id)
    if user:
        user.is_disqualified = not user.is_disqualified
        status = "disqualified" if user.is_disqualified else "reinstated"
        db.session.commit()
        flash(f'Player {user.username} has been {status}!')
    return redirect(url_for('main.admin_panel'))

@main.route('/admin/remove_player/<int:user_id>', methods=['POST'])
@login_required
def remove_player(user_id):
    if current_user.role != 'admin':
        return redirect(url_for('main.index'))
    user = User.query.get(user_id)
    if user:
        user.is_approved = False
        db.session.commit()
        flash(f'Player {user.username} has been removed from active competition.')
    return redirect(url_for('main.admin_panel'))

def apply_match_stats(match):
    home_stats = PlayerSeasonStats.query.filter_by(user_id=match.home_player_id, season_id=match.season_id).first()
    away_stats = PlayerSeasonStats.query.filter_by(user_id=match.away_player_id, season_id=match.season_id).first()
    
    home_stats.played += 1
    away_stats.played += 1
    home_stats.gf += match.home_score
    home_stats.ga += match.away_score
    away_stats.gf += match.away_score
    away_stats.ga += match.home_score
    
    if match.home_score > match.away_score:
        home_stats.wins += 1
        home_stats.points += 3
        away_stats.losses += 1
    elif match.away_score > match.home_score:
        away_stats.wins += 1
        away_stats.points += 3
        home_stats.losses += 1
    else:
        home_stats.draws += 1
        away_stats.draws += 1
        home_stats.points += 1
        away_stats.points += 1
    
    home_stats.gd = home_stats.gf - home_stats.ga
    away_stats.gd = away_stats.gf - away_stats.ga

def revert_match_stats(match):
    home_stats = PlayerSeasonStats.query.filter_by(user_id=match.home_player_id, season_id=match.season_id).first()
    away_stats = PlayerSeasonStats.query.filter_by(user_id=match.away_player_id, season_id=match.season_id).first()
    
    home_stats.played -= 1
    away_stats.played -= 1
    home_stats.gf -= match.home_score
    home_stats.ga -= match.away_score
    away_stats.gf -= match.away_score
    away_stats.ga -= match.home_score
    
    if match.home_score > match.away_score:
        home_stats.wins -= 1
        home_stats.points -= 3
        away_stats.losses -= 1
    elif match.away_score > match.home_score:
        away_stats.wins -= 1
        away_stats.points -= 3
        home_stats.losses -= 1
    else:
        home_stats.draws -= 1
        away_stats.draws -= 1
        home_stats.points -= 1
        away_stats.points -= 1
    
    home_stats.gd = home_stats.gf - home_stats.ga
    away_stats.gd = away_stats.gf - away_stats.ga

@main.route('/fixtures')
def fixtures_list():
    elite_season = Season.query.filter_by(is_active=True, league_tier='Elite').first()
    pro_season = Season.query.filter_by(is_active=True, league_tier='Pro').first()
    
    elite_matches = []
    if elite_season:
        elite_matches = Match.query.filter_by(season_id=elite_season.id).all()
        
    pro_matches = []
    if pro_season:
        pro_matches = Match.query.filter_by(season_id=pro_season.id).all()
        
    return render_template('fixtures.html', 
                          elite_matches=elite_matches, 
                          pro_matches=pro_matches,
                          elite_season=elite_season,
                          pro_season=pro_season)


