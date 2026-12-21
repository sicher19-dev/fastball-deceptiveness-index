import numpy as np, pandas as pd

FB = {'FF', 'SI', 'FC'}
BR = {'SL', 'ST', 'CU', 'KC', 'SV', 'CS'}
OS = {'CH', 'FS', 'FO', 'SC'}
GROUP = {**{p: 'FB' for p in FB}, **{p: 'BR' for p in BR}, **{p: 'OS' for p in OS}}

# model features (pitcher-normalized: arm side positive, lefties mirrored)
FEATS = ['velo', 'ivb', 'hb', 'spin', 'spin_ax', 'ssw',
         'velo_diff', 'ivb_diff', 'hb_diff',
         'ext', 'rel_z', 'rel_x', 'arm_angle', 'is_lhp', 'same_hand']

# display buckets -> (tier, member features)
BUCKETS = {
    'Velocity':            ('body',  ['velo']),
    'Extension':           ('body',  ['ext']),
    'Velo gap vs FB':      ('grip',  ['velo_diff']),
    'Ride / drop (IVB)':   ('grip',  ['ivb']),
    'Run / sweep (HB)':    ('grip',  ['hb']),
    'Shape gap vs FB':     ('grip',  ['ivb_diff', 'hb_diff']),
    'Spin rate':           ('grip',  ['spin']),
    'Spin axis':           ('grip',  ['spin_ax']),
    'Seam-shifted wake':   ('grip',  ['ssw']),
    'Release height':      ('fixed', ['rel_z']),
    'Release side':        ('fixed', ['rel_x']),
    'Arm angle':           ('fixed', ['arm_angle']),
    'Handedness':          ('fixed', ['is_lhp']),
    'Batter matchup':      ('fixed', ['same_hand']),
}


def wrap(a):
    return (a + 180) % 360 - 180


def inferred_axis(pfx_x_ft, pfx_z_ft):
    # catcher view; 180 = pure backspin
    return (180 + np.degrees(np.arctan2(-pfx_x_ft, pfx_z_ft))) % 360


def build(df):
    d = df[df.pitch_type.isin(GROUP)].copy()
    d = d.dropna(subset=['release_speed', 'pfx_x', 'pfx_z', 'release_spin_rate', 'spin_axis',
                         'release_extension', 'release_pos_z', 'release_pos_x', 'delta_run_exp'])
    lhp = (d.p_throws == 'L').values
    sgn = np.where(lhp, 1.0, -1.0)            # RHP arm side = negative pfx_x
    d['grp'] = d.pitch_type.map(GROUP)
    d['velo'] = d.release_speed
    d['ivb'] = d.pfx_z * 12
    d['hb'] = d.pfx_x * 12 * sgn
    d['spin'] = d.release_spin_rate
    inf = inferred_axis(d.pfx_x.values, d.pfx_z.values)
    dev = wrap(d.spin_axis.values - inf)
    # + = movement beyond what spin axis explains (seam effects), arm-side mirrored
    d['ssw'] = np.where(lhp, dev, -dev)
    d['spin_ax'] = np.where(lhp, 360 - d.spin_axis, d.spin_axis)
    d['ext'] = d.release_extension
    d['rel_z'] = d.release_pos_z
    d['rel_x'] = d.release_pos_x * sgn       # arm side positive (RHP release_pos_x is negative)
    d['arm_angle'] = d.arm_angle
    d['is_lhp'] = lhp.astype(int)
    d['same_hand'] = (d.stand == d.p_throws).astype(int)

    # primary fastball per pitcher (most-thrown of FF/SI, else FC)
    fbp = d[d.pitch_type.isin(['FF', 'SI'])]
    if len(fbp) == 0:
        fbp = d[d.pitch_type == 'FC']
    prim = (fbp.groupby(['pitcher', 'pitch_type']).size().reset_index(name='n')
            .sort_values('n').drop_duplicates('pitcher', keep='last'))
    fc_only = d[d.pitch_type == 'FC'].groupby('pitcher').size().reset_index(name='n')
    fc_only = fc_only[~fc_only.pitcher.isin(prim.pitcher)].assign(pitch_type='FC')
    prim = pd.concat([prim, fc_only])
    ref = (d.merge(prim[['pitcher', 'pitch_type']], on=['pitcher', 'pitch_type'])
           .groupby('pitcher')[['velo', 'ivb', 'hb']].mean().add_prefix('fb_'))
    d = d.join(ref, on='pitcher')
    d['velo_diff'] = d.velo - d.fb_velo
    d['ivb_diff'] = d.ivb - d.fb_ivb
    d['hb_diff'] = d.hb - d.fb_hb
    return d


def denoised_target(d):
    """Count-neutral run value per pitch: each outcome class (ball, called strike,
    whiff, foul, HBP) gets its season-average run value across all counts; balls in
    play get the average run value of their expected-wOBA bin (strips defense, luck
    and count leverage)."""
    y = d.delta_run_exp.astype(float)
    desc = d.description.replace({'blocked_ball': 'ball', 'swinging_strike_blocked': 'swinging_strike',
                                  'foul_tip': 'swinging_strike', 'foul_bunt': 'foul', 'missed_bunt': 'swinging_strike',
                                  'bunt_foul_tip': 'foul', 'pitchout': 'ball'})
    bip = desc.eq('hit_into_play')
    key = desc.where(~bip, 'bip|' + pd.cut(d.estimated_woba_using_speedangle.fillna(-1),
                                            np.r_[-2, np.linspace(0, 2.1, 43)]).astype(str))
    return y.groupby(key).transform('mean')
