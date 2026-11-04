#!/usr/bin/env python3
"""
招聘数据分析与AI薪资预测系统 — 科研级数据可视化
====================================================
Generate 18 publication-quality figures for the Recruitment Data Analysis system.
Follows scipilot-figure-skill best practices:
- Chinese font support (Microsoft YaHei / SimHei)
- Colorblind-friendly Okabe-Ito palette
- Vector export (PDF/SVG) + PNG preview
- 300 DPI minimum
- Proper error bar documentation
"""

import pandas as pd
import numpy as np
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import matplotlib.ticker as mticker
from matplotlib.gridspec import GridSpec
import seaborn as sns
from scipy import stats
from collections import Counter
import argparse
import os, warnings

warnings.filterwarnings('ignore')

# ============================================================
# 0. Global Setup — Chinese fonts + publication style
# ============================================================
def setup_chinese():
    """Configure matplotlib for Chinese text rendering."""
    # Priority: Noto Sans CJK SC > Microsoft YaHei > SimHei
    preferred = ['Noto Sans SC', 'Microsoft YaHei', 'SimHei', 'Noto Serif SC', 'STSong']
    available = [f.name for f in fm.fontManager.ttflist]
    found = None
    for name in preferred:
        if name in available:
            found = name
            break
    if found is None:
        print("WARNING: No CJK font found, Chinese characters may render as boxes")
        found = 'sans-serif'

    plt.rcParams.update({
        'font.family': 'sans-serif',
        'font.sans-serif': [found, 'DejaVu Sans', 'Arial'],
        'axes.unicode_minus': False,
        'mathtext.fontset': 'stix',
        'pdf.fonttype': 42,      # Embed TrueType fonts (journal requirement)
        'ps.fonttype': 42,
        'svg.fonttype': 'none',  # Let SVG renderer handle fonts
    })
    return found

FONT_NAME = setup_chinese()

# Okabe-Ito colorblind-friendly palette
CBP = ['#000000', '#E69F00', '#56B4E9', '#009E73', '#F0E442',
       '#0072B2', '#D55E00', '#CC79A7', '#999999', '#66C2A5']

# Nature-style figure sizing
SINGLE_COL = (3.5, 2.625)   # Nature single column
DOUBLE_COL = (7.2, 5.4)     # Nature double column
WIDE_SINGLE = (5.5, 3.5)    # Extended single column
SQUARE = (4.5, 4.5)         # Square figure

# Set seaborn style
sns.set_style("ticks")
sns.set_context("paper", font_scale=1.0)

# ============================================================
# 1. Load & Prepare Data
# ============================================================
parser = argparse.ArgumentParser(description='Generate recruitment analysis figures.')
parser.add_argument('--input', required=True, help='Cleaned CSV with normalized fields and numeric salaries')
DATA_PATH = parser.parse_args().input
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

df = pd.read_csv(DATA_PATH)
print(f"Loaded {len(df)} records from {DATA_PATH}")

# Clean salary — remove extreme outliers for better visualization
q_low, q_high = df['avg_salary'].quantile([0.01, 0.99])
df_clean = df[(df['avg_salary'] >= q_low) & (df['avg_salary'] <= q_high)].copy()

# Define education order
EDU_ORDER = ['学历不限', '大专', '本科', '硕士', '博士']
EXP_ORDER = ['1年以下', '在校/应届', '1-3年', '3-5年', '5-10年', '10年以上', '经验不限']

# Clean and standardize education
edu_map = {e: e for e in EDU_ORDER}
df_clean['education_std'] = df_clean['education'].map(lambda x: x if x in EDU_ORDER else '本科')

# Function to save figures
def save_fig(fig, basename, dpi=300):
    """Save figure in multiple formats."""
    stem = os.path.join(OUT_DIR, basename)
    fig.savefig(f"{stem}.pdf", dpi=dpi, bbox_inches='tight', pad_inches=0.1,
                facecolor='white', edgecolor='none')
    fig.savefig(f"{stem}.png", dpi=dpi, bbox_inches='tight', pad_inches=0.1,
                facecolor='white', edgecolor='none')
    fig.savefig(f"{stem}.svg", dpi=dpi, bbox_inches='tight', pad_inches=0.1,
                facecolor='white', edgecolor='none')
    print(f"  [OK] Saved {basename}.{{pdf,png,svg}}")
    return f"{stem}.pdf"

def add_panel_label(ax, label, x=-0.08, y=1.05, fontsize=11, weight='bold'):
    """Add panel label (a, b, c...) to an axis."""
    ax.text(x, y, label, transform=ax.transAxes, fontsize=fontsize,
            fontweight=weight, va='bottom', ha='left',
            fontfamily=FONT_NAME)

# ============================================================
# 2. Generate All Figures
# ============================================================

# --- Figure 1: Top 20 Hottest Cities by Job Count ---
print("\n[1/18] Top 20 hottest cities by job count")
city_counts = df['city'].value_counts().head(20)
fig, ax = plt.subplots(figsize=(5.5, 5.5))
colors = sns.color_palette('viridis', n_colors=20)[::-1]
bars = ax.barh(range(len(city_counts)), city_counts.values, color=colors, edgecolor='white', linewidth=0.5)
ax.set_yticks(range(len(city_counts)))
ax.set_yticklabels(city_counts.index, fontsize=8)
ax.set_xlabel('招聘岗位数量 (Job Postings)', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('招聘最热城市 TOP 20', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.invert_yaxis()
# Add value labels
for i, (v, city) in enumerate(zip(city_counts.values, city_counts.index)):
    ax.text(v + 5, i, str(v), va='center', fontsize=7.5, fontfamily=FONT_NAME)
ax.set_xlim(0, city_counts.max() * 1.12)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.tick_params(labelsize=8)
fig.tight_layout()
save_fig(fig, 'fig01_top20_cities_by_count')
plt.close(fig)

# --- Figure 2: Top 15 Cities by Average Salary ---
print("[2/18] Top 15 cities by average salary")
city_salary = df_clean.groupby('city').agg(
    mean_salary=('avg_salary', 'mean'),
    std_salary=('avg_salary', 'std'),
    count=('avg_salary', 'count')
).query('count >= 5').sort_values('mean_salary', ascending=False).head(15)

fig, ax = plt.subplots(figsize=(5.5, 5.5))
colors = sns.color_palette('magma', n_colors=len(city_salary))[::-1]
bars = ax.barh(range(len(city_salary)), city_salary['mean_salary'].values,
               xerr=city_salary['std_salary'].values, color=colors,
               edgecolor='white', linewidth=0.5, capsize=3, error_kw={'linewidth': 1.2})
ax.set_yticks(range(len(city_salary)))
ax.set_yticklabels(city_salary.index, fontsize=8)
ax.set_xlabel('平均月薪 (元) Average Monthly Salary (CNY)', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('平均薪资最高城市 TOP 15', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.invert_yaxis()
for i, (v, n) in enumerate(zip(city_salary['mean_salary'].values, city_salary['count'].values)):
    ax.text(v + 400, i, f'¥{v:,.0f} (n={n})', va='center', fontsize=7, fontfamily=FONT_NAME)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.tick_params(labelsize=8)
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
fig.tight_layout()
save_fig(fig, 'fig02_top15_cities_by_salary')
plt.close(fig)

# --- Figure 3: Salary Distribution by Education Level (Violin + Box + Strip) ---
print("[3/18] Salary distribution by education level")
edu_data = df_clean[df_clean['education'].isin(EDU_ORDER)].copy()
edu_data['education'] = pd.Categorical(edu_data['education'], categories=EDU_ORDER, ordered=True)
edu_data = edu_data.sort_values('education')

fig, ax = plt.subplots(figsize=(6.5, 4.5))
parts = ax.violinplot(
    [edu_data[edu_data['education'] == e]['avg_salary'].dropna().values for e in EDU_ORDER],
    positions=range(len(EDU_ORDER)), showmeans=False, showmedians=True,
    widths=0.7, bw_method='scott'
)
for i, body in enumerate(parts['bodies']):
    body.set_facecolor(CBP[i % len(CBP)])
    body.set_alpha(0.55)
    body.set_edgecolor('black')
    body.set_linewidth(0.8)
for partname in ('cbars', 'cmins', 'cmaxes', 'cmedians'):
    if partname in parts:
        parts[partname].set_edgecolor('black')
        parts[partname].set_linewidth(1.0)

# Overlay stripplot
for i, edu in enumerate(EDU_ORDER):
    vals = edu_data[edu_data['education'] == edu]['avg_salary'].dropna().values
    jitter = np.random.default_rng(42).uniform(-0.18, 0.18, len(vals))
    ax.scatter(np.full_like(vals, i) + jitter, vals, alpha=0.25, s=8,
               color=CBP[i % len(CBP)], edgecolor='none', rasterized=True)

ax.set_xticks(range(len(EDU_ORDER)))
ax.set_xticklabels(EDU_ORDER, fontsize=10)
ax.set_ylabel('平均月薪 (元)', fontsize=11, fontfamily=FONT_NAME)
ax.set_title('不同学历薪资分布', fontsize=14, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.tick_params(labelsize=9)
# Add sample size
for i, edu in enumerate(EDU_ORDER):
    n = edu_data[edu_data['education'] == edu].shape[0]
    ax.text(i, ax.get_ylim()[1] * 0.97, f'n={n}', ha='center', fontsize=7.5,
            fontfamily=FONT_NAME, color='gray')
fig.tight_layout()
save_fig(fig, 'fig03_salary_by_education')
plt.close(fig)

# --- Figure 4: Salary Distribution by Experience Level (Box + Strip) ---
print("[4/18] Salary distribution by experience level")
exp_data = df_clean[df_clean['experience'].isin(EXP_ORDER)].copy()
exp_data['experience'] = pd.Categorical(exp_data['experience'], categories=EXP_ORDER, ordered=True)
exp_data = exp_data.sort_values('experience')

fig, ax = plt.subplots(figsize=(6.5, 4.5))
bp = ax.boxplot(
    [exp_data[exp_data['experience'] == e]['avg_salary'].dropna().values for e in EXP_ORDER],
    positions=range(len(EXP_ORDER)), widths=0.5, patch_artist=True,
    showfliers=True, flierprops={'marker': 'o', 'markersize': 3, 'alpha': 0.3},
    medianprops={'color': 'black', 'linewidth': 1.5}
)
for i, box in enumerate(bp['boxes']):
    box.set_facecolor(CBP[i % len(CBP)])
    box.set_alpha(0.6)
    box.set_edgecolor('black')
    box.set_linewidth(0.8)

# Overlay stripplot
for i, exp in enumerate(EXP_ORDER):
    vals = exp_data[exp_data['experience'] == exp]['avg_salary'].dropna().values
    jitter = np.random.default_rng(42).uniform(-0.15, 0.15, len(vals))
    ax.scatter(np.full_like(vals, i) + jitter, vals, alpha=0.25, s=8,
               color=CBP[i % len(CBP)], edgecolor='none', rasterized=True)

ax.set_xticks(range(len(EXP_ORDER)))
ax.set_xticklabels(EXP_ORDER, fontsize=9, rotation=20)
ax.set_ylabel('平均月薪 (元)', fontsize=11, fontfamily=FONT_NAME)
ax.set_title('不同工作经验薪资分布', fontsize=14, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
for i, exp in enumerate(EXP_ORDER):
    n = exp_data[exp_data['experience'] == exp].shape[0]
    ax.text(i, ax.get_ylim()[1] * 0.97, f'n={n}', ha='center', fontsize=7, fontfamily=FONT_NAME, color='gray')
fig.tight_layout()
save_fig(fig, 'fig04_salary_by_experience')
plt.close(fig)

# --- Figure 5: Top 15 Job Types by Count ---
print("[5/18] Top 15 job types by count")
type_counts = df['type'].value_counts().head(15)
fig, ax = plt.subplots(figsize=(5.5, 5.5))
colors = sns.color_palette('crest', n_colors=len(type_counts))[::-1]
bars = ax.barh(range(len(type_counts)), type_counts.values, color=colors, edgecolor='white', linewidth=0.5)
ax.set_yticks(range(len(type_counts)))
ax.set_yticklabels(type_counts.index, fontsize=8)
ax.set_xlabel('岗位数量', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('热门岗位类型 TOP 15', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.invert_yaxis()
for i, v in enumerate(type_counts.values):
    ax.text(v + 1, i, str(v), va='center', fontsize=7.5, fontfamily=FONT_NAME)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.tick_params(labelsize=8)
fig.tight_layout()
save_fig(fig, 'fig05_top15_job_types')
plt.close(fig)

# --- Figure 6: Top 15 Job Types by Average Salary ---
print("[6/18] Top 15 job types by average salary")
type_salary = df_clean.groupby('type').agg(
    mean_salary=('avg_salary', 'mean'), count=('avg_salary', 'count')
).query('count >= 8').sort_values('mean_salary', ascending=False).head(15)

fig, ax = plt.subplots(figsize=(5.5, 5.5))
colors = sns.color_palette('rocket', n_colors=len(type_salary))[::-1]
ax.barh(range(len(type_salary)), type_salary['mean_salary'].values,
        color=colors, edgecolor='white', linewidth=0.5)
ax.set_yticks(range(len(type_salary)))
ax.set_yticklabels(type_salary.index, fontsize=8)
ax.set_xlabel('平均月薪 (元)', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('各岗位平均薪资 TOP 15', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.invert_yaxis()
for i, (v, n) in enumerate(zip(type_salary['mean_salary'].values, type_salary['count'].values)):
    ax.text(v + 200, i, f'¥{v:,.0f} (n={n})', va='center', fontsize=7, fontfamily=FONT_NAME)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.tick_params(labelsize=8)
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
fig.tight_layout()
save_fig(fig, 'fig06_top15_job_types_salary')
plt.close(fig)

# --- Figure 7: Industry Distribution TOP 12 ---
print("[7/18] Industry distribution top 12")
ind_counts = df['industry_category'].value_counts().head(12)
fig, ax = plt.subplots(figsize=(5.5, 5.0))
colors = sns.color_palette('mako', n_colors=len(ind_counts))[::-1]
ax.barh(range(len(ind_counts)), ind_counts.values, color=colors, edgecolor='white', linewidth=0.5)
ax.set_yticks(range(len(ind_counts)))
ax.set_yticklabels(ind_counts.index, fontsize=8.5)
ax.set_xlabel('岗位数量', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('热门行业 TOP 12', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.invert_yaxis()
for i, v in enumerate(ind_counts.values):
    ax.text(v + 2, i, str(v), va='center', fontsize=8, fontfamily=FONT_NAME)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'fig07_industry_distribution')
plt.close(fig)

# --- Figure 8: Industry Average Salary Comparison ---
print("[8/18] Industry average salary comparison")
ind_salary = df_clean.groupby('industry_category').agg(
    mean_salary=('avg_salary', 'mean'), count=('avg_salary', 'count')
).query('count >= 10').sort_values('mean_salary', ascending=False).head(12)

fig, ax = plt.subplots(figsize=(5.5, 5.0))
colors = sns.color_palette('flare', n_colors=len(ind_salary))[::-1]
ax.barh(range(len(ind_salary)), ind_salary['mean_salary'].values,
        color=colors, edgecolor='white', linewidth=0.5)
ax.set_yticks(range(len(ind_salary)))
ax.set_yticklabels(ind_salary.index, fontsize=8.5)
ax.set_xlabel('平均月薪 (元)', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('各行业平均薪资对比 TOP 12', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.invert_yaxis()
for i, (v, n) in enumerate(zip(ind_salary['mean_salary'].values, ind_salary['count'].values)):
    ax.text(v + 200, i, f'¥{v:,.0f} (n={n})', va='center', fontsize=7.5, fontfamily=FONT_NAME)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
fig.tight_layout()
save_fig(fig, 'fig08_industry_salary')
plt.close(fig)

# --- Figure 9: Company Scale vs Salary (Box Plot) ---
print("[9/18] Company scale vs salary")
scale_order = ['0-20', '20-99', '100-499', '500-999', '1000-9999', '10000+']
scale_data = df_clean[df_clean['scale'].isin(scale_order)].copy()

fig, ax = plt.subplots(figsize=(6.0, 4.5))
bp = ax.boxplot(
    [scale_data[scale_data['scale'] == s]['avg_salary'].dropna().values for s in scale_order],
    positions=range(len(scale_order)), widths=0.5, patch_artist=True,
    showfliers=True, flierprops={'marker': 'o', 'markersize': 2.5, 'alpha': 0.25},
    medianprops={'color': 'black', 'linewidth': 1.5}
)
for i, box in enumerate(bp['boxes']):
    box.set_facecolor(CBP[i % len(CBP)])
    box.set_alpha(0.55)
    box.set_edgecolor('black')
    box.set_linewidth(0.8)

ax.set_xticks(range(len(scale_order)))
ax.set_xticklabels(scale_order, fontsize=9)
ax.set_xlabel('公司规模 (Company Scale)', fontsize=11, fontfamily=FONT_NAME)
ax.set_ylabel('平均月薪 (元)', fontsize=11, fontfamily=FONT_NAME)
ax.set_title('公司规模与薪资关系', fontsize=14, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
for i, s in enumerate(scale_order):
    n = scale_data[scale_data['scale'] == s].shape[0]
    ax.text(i, ax.get_ylim()[1] * 0.97, f'n={n}', ha='center', fontsize=7.5,
            fontfamily=FONT_NAME, color='gray')
fig.tight_layout()
save_fig(fig, 'fig09_company_scale_vs_salary')
plt.close(fig)

# --- Figure 10: Technical Skill Word Cloud ---
print("[10/18] Technical skill word cloud")
from wordcloud import WordCloud

all_skills_text = df['skill'].dropna().str.replace(',', ' ').str.replace('，', ' ')
text = ' '.join(all_skills_text.tolist())

# Chinese word cloud with font
# Find CJK font for wordcloud
cjk_font_path = None
for f in fm.fontManager.ttflist:
    if 'YaHei' in f.name and 'msyh.ttc' in f.fname:
        cjk_font_path = f.fname
        break
if not cjk_font_path:
    for f in fm.fontManager.ttflist:
        if 'SimHei' in f.name:
            cjk_font_path = f.fname
            break

wc = WordCloud(
    font_path=cjk_font_path,
    width=1600, height=1200,
    background_color='white',
    max_words=100,
    colormap='viridis',
    collocations=False,
    max_font_size=200,
    min_font_size=14,
    prefer_horizontal=0.7,
    random_state=42,
).generate(text)

fig, ax = plt.subplots(figsize=(8, 6))
ax.imshow(wc, interpolation='bilinear')
ax.axis('off')
ax.set_title('招聘专业技术术语词云', fontsize=16, fontweight='bold', fontfamily=FONT_NAME, pad=15)
fig.tight_layout(pad=0)
save_fig(fig, 'fig10_skill_wordcloud')
plt.close(fig)

# --- Figure 11: Salary Distribution Histogram + KDE ---
print("[11/18] Salary distribution histogram + KDE")
fig, ax = plt.subplots(figsize=(6, 4))
sns.histplot(df_clean['avg_salary'].dropna(), bins=50, kde=True,
             color=CBP[2], edgecolor='white', linewidth=0.3,
             alpha=0.7, ax=ax, stat='density')
ax.axvline(df_clean['avg_salary'].median(), color=CBP[0], linestyle='--',
           linewidth=1.5, label=f'Median: ¥{df_clean["avg_salary"].median():,.0f}')
ax.axvline(df_clean['avg_salary'].mean(), color=CBP[1], linestyle='-.',
           linewidth=1.5, label=f'Mean: ¥{df_clean["avg_salary"].mean():,.0f}')
ax.set_xlabel('平均月薪 (元)', fontsize=11, fontfamily=FONT_NAME)
ax.set_ylabel('概率密度 (Density)', fontsize=11, fontfamily=FONT_NAME)
ax.set_title('招聘岗位薪资分布', fontsize=14, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.legend(fontsize=9, loc='upper right', frameon=True, fancybox=True,
          prop={'family': FONT_NAME})
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
# Add skewness annotation
skew_val = df_clean['avg_salary'].skew()
ax.text(0.95, 0.85, f'Skewness = {skew_val:.2f}\nn = {len(df_clean):,}',
        transform=ax.transAxes, fontsize=9, ha='right', fontfamily=FONT_NAME,
        bbox=dict(boxstyle='round,pad=0.3', facecolor='white', alpha=0.8, edgecolor='gray'))
fig.tight_layout()
save_fig(fig, 'fig11_salary_distribution')
plt.close(fig)

# --- Figure 12: Education Level Distribution (Bar + Donut) ---
print("[12/18] Education level distribution")
edu_counts = df['education'].value_counts()
edu_order_plot = [e for e in EDU_ORDER if e in edu_counts.index]

fig = plt.figure(figsize=(7.2, 3.8))
gs = GridSpec(1, 2, figure=fig, width_ratios=[1.2, 1], wspace=0.35)

# Left: Bar chart
ax1 = fig.add_subplot(gs[0, 0])
colors_edu = sns.color_palette('Set2', n_colors=len(edu_order_plot))
bars = ax1.bar(range(len(edu_order_plot)), [edu_counts.get(e, 0) for e in edu_order_plot],
               color=colors_edu, edgecolor='white', linewidth=0.8)
ax1.set_xticks(range(len(edu_order_plot)))
ax1.set_xticklabels(edu_order_plot, fontsize=9)
ax1.set_ylabel('岗位数量', fontsize=10, fontfamily=FONT_NAME)
ax1.set_title('学历要求分布', fontsize=12, fontweight='bold', fontfamily=FONT_NAME)
ax1.spines['top'].set_visible(False)
ax1.spines['right'].set_visible(False)
for i, v in enumerate([edu_counts.get(e, 0) for e in edu_order_plot]):
    ax1.text(i, v + 5, f'{v}\n({v/len(df)*100:.1f}%)', ha='center', fontsize=7.5, fontfamily=FONT_NAME)

# Right: Donut chart
ax2 = fig.add_subplot(gs[0, 1])
wedges, texts, autotexts = ax2.pie(
    [edu_counts.get(e, 0) for e in edu_order_plot],
    labels=edu_order_plot, autopct='%1.1f%%',
    colors=colors_edu, startangle=90,
    pctdistance=0.78, labeldistance=1.12,
    textprops={'fontsize': 8, 'fontfamily': FONT_NAME}
)
# Create donut hole
centre_circle = plt.Circle((0, 0), 0.55, fc='white', linewidth=0)
ax2.add_artist(centre_circle)
for t in autotexts:
    t.set_fontsize(7.5)
ax2.set_title('学历占比', fontsize=12, fontweight='bold', fontfamily=FONT_NAME)
fig.tight_layout()
save_fig(fig, 'fig12_education_distribution')
plt.close(fig)

# --- Figure 13: Experience Level Distribution ---
print("[13/18] Experience level distribution")
exp_counts = df['experience'].value_counts()
exp_order_plot = [e for e in EXP_ORDER if e in exp_counts.index]

fig, ax = plt.subplots(figsize=(5.5, 4))
colors_exp = sns.color_palette('Set3', n_colors=len(exp_order_plot))
bars = ax.bar(range(len(exp_order_plot)), [exp_counts.get(e, 0) for e in exp_order_plot],
              color=colors_exp, edgecolor='white', linewidth=0.8)
ax.set_xticks(range(len(exp_order_plot)))
ax.set_xticklabels(exp_order_plot, fontsize=8.5, rotation=20)
ax.set_ylabel('岗位数量', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('工作经验要求分布', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
for i, v in enumerate([exp_counts.get(e, 0) for e in exp_order_plot]):
    ax.text(i, v + 5, f'{v}\n({v/len(df)*100:.1f}%)', ha='center', fontsize=7.5, fontfamily=FONT_NAME)
fig.tight_layout()
save_fig(fig, 'fig13_experience_distribution')
plt.close(fig)

# --- Figure 14: Multi-panel — City Analysis (Count Map + Salary Map) ---
print("[14/18] Multi-panel city analysis")
city_stats = df_clean.groupby('city').agg(
    count=('avg_salary', 'count'),
    mean_salary=('avg_salary', 'mean'),
    median_salary=('avg_salary', 'median')
).query('count >= 3')

fig, axes = plt.subplots(1, 2, figsize=(7.2, 4.5))
add_panel_label(axes[0], 'a', x=-0.06, y=1.04)
add_panel_label(axes[1], 'b', x=-0.06, y=1.04)

# Panel a: City count vs salary scatter
top_cities_30 = city_stats.nlargest(30, 'count')
axes[0].scatter(top_cities_30['count'], top_cities_30['mean_salary'],
                s=top_cities_30['count'] * 0.8, c=top_cities_30['mean_salary'],
                cmap='YlOrRd', alpha=0.7, edgecolors='gray', linewidth=0.4)
for city, row in top_cities_30.iterrows():
    axes[0].annotate(city, (row['count'], row['mean_salary']),
                     fontsize=5.5, ha='center', va='bottom', fontfamily=FONT_NAME,
                     xytext=(0, 4), textcoords='offset points', alpha=0.8)
axes[0].set_xlabel('岗位数量', fontsize=10, fontfamily=FONT_NAME)
axes[0].set_ylabel('平均月薪 (元)', fontsize=10, fontfamily=FONT_NAME)
axes[0].set_title('城市岗位数量 vs 平均薪资', fontsize=11, fontweight='bold', fontfamily=FONT_NAME)
axes[0].spines['top'].set_visible(False)
axes[0].spines['right'].set_visible(False)
axes[0].yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))

# Panel b: City salary bar chart (top 10)
top10_salary = city_stats.nlargest(10, 'mean_salary')[['mean_salary']]
colors_city = sns.color_palette('magma', n_colors=10)[::-1]
axes[1].barh(range(9, -1, -1), top10_salary['mean_salary'].values, color=colors_city,
             edgecolor='white', linewidth=0.5, height=0.65)
axes[1].set_yticks(range(9, -1, -1))
axes[1].set_yticklabels(top10_salary.index, fontsize=8)
axes[1].set_xlabel('平均月薪 (元)', fontsize=10, fontfamily=FONT_NAME)
axes[1].set_title('平均薪资最高城市 TOP 10', fontsize=11, fontweight='bold', fontfamily=FONT_NAME)
axes[1].spines['top'].set_visible(False)
axes[1].spines['right'].set_visible(False)
axes[1].xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
fig.tight_layout()
save_fig(fig, 'fig14_city_analysis_multipanel')
plt.close(fig)

# --- Figure 15: Industry × Education Salary Heatmap ---
print("[15/18] Industry × Education salary heatmap")
ind_edu = df_clean.dropna(subset=['industry_category']).copy()
ind_edu = ind_edu[ind_edu['education'].isin(EDU_ORDER)]
top_inds = ind_edu['industry_category'].value_counts().head(10).index
ind_edu_filt = ind_edu[ind_edu['industry_category'].isin(top_inds)]
pivot_ie = ind_edu_filt.pivot_table(
    values='avg_salary', index='industry_category', columns='education',
    aggfunc='mean'
)
# Reorder columns
pivot_ie = pivot_ie[[e for e in EDU_ORDER if e in pivot_ie.columns]]

fig, ax = plt.subplots(figsize=(7, 5))
sns.heatmap(pivot_ie, annot=True, fmt='.0f', cmap='YlOrRd',
            linewidths=0.8, linecolor='white', cbar_kws={'label': '平均月薪 (元)',
            'shrink': 0.8}, ax=ax, annot_kws={'fontsize': 8, 'fontfamily': FONT_NAME})
ax.set_title('行业 × 学历 平均薪资热力图', fontsize=14, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.set_xlabel('学历', fontsize=11, fontfamily=FONT_NAME)
ax.set_ylabel('行业', fontsize=11, fontfamily=FONT_NAME)
ax.tick_params(labelsize=9)
cbar = ax.collections[0].colorbar
cbar.ax.tick_params(labelsize=8)
fig.tight_layout()
save_fig(fig, 'fig15_industry_education_heatmap')
plt.close(fig)

# --- Figure 16: Experience × Education Salary Heatmap ---
print("[16/18] Experience × Education salary heatmap")
exp_edu = df_clean[df_clean['education'].isin(EDU_ORDER) & df_clean['experience'].isin(EXP_ORDER)]
pivot_ee = exp_edu.pivot_table(
    values='avg_salary', index='experience', columns='education', aggfunc='mean'
)
pivot_ee = pivot_ee[[e for e in EDU_ORDER if e in pivot_ee.columns]]
exp_order_pivot = [e for e in EXP_ORDER if e in pivot_ee.index]
pivot_ee = pivot_ee.loc[exp_order_pivot]

fig, ax = plt.subplots(figsize=(7, 4.8))
sns.heatmap(pivot_ee, annot=True, fmt='.0f', cmap='YlOrRd',
            linewidths=0.8, linecolor='white',
            cbar_kws={'label': '平均月薪 (元)', 'shrink': 0.8}, ax=ax,
            annot_kws={'fontsize': 8, 'fontfamily': FONT_NAME})
ax.set_title('工作经验 × 学历 平均薪资热力图', fontsize=14, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.set_xlabel('学历', fontsize=11, fontfamily=FONT_NAME)
ax.set_ylabel('工作经验', fontsize=11, fontfamily=FONT_NAME)
ax.tick_params(labelsize=9)
cbar = ax.collections[0].colorbar
cbar.ax.tick_params(labelsize=8)
fig.tight_layout()
save_fig(fig, 'fig16_experience_education_heatmap')
plt.close(fig)

# --- Figure 17: Top Welfare Benefits Analysis ---
print("[17/18] Top welfare benefits analysis")
all_welfare = df['welfare'].dropna().str.split(',').explode().str.strip()
wf_counts = all_welfare.value_counts().head(15)

fig, ax = plt.subplots(figsize=(5.5, 5.0))
colors_wf = sns.color_palette('light:#5A9', n_colors=len(wf_counts))[::-1]
bars = ax.barh(range(len(wf_counts)), wf_counts.values, color=colors_wf, edgecolor='white', linewidth=0.5)
ax.set_yticks(range(len(wf_counts)))
ax.set_yticklabels(wf_counts.index, fontsize=8.5)
ax.set_xlabel('出现次数', fontsize=10, fontfamily=FONT_NAME)
ax.set_title('热门福利待遇 TOP 15', fontsize=13, fontweight='bold', fontfamily=FONT_NAME, pad=12)
ax.invert_yaxis()
for i, v in enumerate(wf_counts.values):
    ax.text(v + 3, i, str(v), va='center', fontsize=7.5, fontfamily=FONT_NAME)
ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
fig.tight_layout()
save_fig(fig, 'fig17_welfare_analysis')
plt.close(fig)

# --- Figure 18: Salary Correlation & Pairplot Matrix ---
print("[18/18] Salary correlation pairplot")
salary_cols = ['min_salary', 'max_salary', 'avg_salary']
corr_df = df_clean[salary_cols].dropna()
corr_matrix = corr_df.corr()

fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.8))
add_panel_label(axes[0], 'a', x=-0.06, y=1.04)
add_panel_label(axes[1], 'b', x=-0.06, y=1.04)

# Panel a: Correlation heatmap
sns.heatmap(corr_matrix, annot=True, fmt='.3f', cmap='RdBu_r', center=0.9,
            linewidths=1, linecolor='white', square=True,
            cbar_kws={'shrink': 0.7, 'label': 'Pearson r'}, ax=axes[0],
            annot_kws={'fontsize': 10})
axes[0].set_title('薪资变量相关性矩阵', fontsize=11, fontweight='bold', fontfamily=FONT_NAME)
cn_labels = ['最低薪资', '最高薪资', '平均薪资']
axes[0].set_xticklabels(cn_labels, fontsize=9, fontfamily=FONT_NAME)
axes[0].set_yticklabels(cn_labels, fontsize=9, fontfamily=FONT_NAME)

# Panel b: Scatter with regression (min_salary vs max_salary)
sample = corr_df.sample(min(500, len(corr_df)), random_state=42)
axes[1].scatter(sample['min_salary'], sample['max_salary'],
                alpha=0.35, s=12, c=CBP[2], edgecolor='none', rasterized=True)
# Add regression line
from numpy.polynomial.polynomial import polyfit
x_fit = sample['min_salary'].values
y_fit = sample['max_salary'].values
b, m = polyfit(x_fit, y_fit, 1)
x_line = np.linspace(x_fit.min(), x_fit.max(), 100)
axes[1].plot(x_line, b + m * x_line, color=CBP[0], linewidth=2, linestyle='--',
             label=f'y = {m:.2f}x + {b:.0f}')
r_val = corr_matrix.loc['min_salary', 'max_salary']
axes[1].text(0.05, 0.92, f'r = {r_val:.3f}', transform=axes[1].transAxes,
             fontsize=10, fontfamily=FONT_NAME,
             bbox=dict(boxstyle='round', facecolor='white', alpha=0.8))
axes[1].set_xlabel('最低薪资 (元)', fontsize=10, fontfamily=FONT_NAME)
axes[1].set_ylabel('最高薪资 (元)', fontsize=10, fontfamily=FONT_NAME)
axes[1].set_title('最低薪资 vs 最高薪资', fontsize=11, fontweight='bold', fontfamily=FONT_NAME)
axes[1].legend(fontsize=8, prop={'family': FONT_NAME})
axes[1].spines['top'].set_visible(False)
axes[1].spines['right'].set_visible(False)
axes[1].xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))
axes[1].yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f'¥{x/1000:.0f}k'))

fig.tight_layout()
save_fig(fig, 'fig18_salary_correlation_matrix')
plt.close(fig)

# ============================================================
# 3. Summary
# ============================================================
print("\n" + "=" * 60)
print("[DONE] All 18 figures generated successfully!")
print(f"   Output directory: {OUT_DIR}")
print("=" * 60)

# List all generated files
for f in sorted(os.listdir(OUT_DIR)):
    if f.endswith('.pdf') or f.endswith('.png') or f.endswith('.svg'):
        size_kb = os.path.getsize(os.path.join(OUT_DIR, f)) / 1024
        print(f"   {f} ({size_kb:.1f} KB)")
