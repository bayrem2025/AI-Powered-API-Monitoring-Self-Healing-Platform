"""
EDA complète des métriques API pour la plateforme AI-Powered API Monitoring.
Exécution : python ai_engine/eda.py
"""

import warnings
warnings.filterwarnings("ignore")

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import seaborn as sns
from pathlib import Path

PLOTS_DIR = Path("data/plots")
PLOTS_DIR.mkdir(parents=True, exist_ok=True)
CSV_PATH  = Path("data/metrics.csv")

sns.set_theme(style="darkgrid", palette="muted")
plt.rcParams.update({"figure.dpi": 120, "figure.figsize": (10, 5)})
SEP = "─" * 60


def save(fig, name):
    path = PLOTS_DIR / name
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"  [✓] {path}")


def section1_load(csv_path):
    print(f"\n{SEP}\nSECTION 1 — Chargement et aperçu\n{SEP}")
    df = pd.read_csv(csv_path)
    df["timestamp"]   = pd.to_datetime(df["timestamp"], utc=True)
    df["success"]     = df["success"].astype(bool)
    df["status_code"] = df["status_code"].astype(int)
    print(f"Shape        : {df.shape}")
    print(f"Dtypes :\n{df.dtypes}")
    print(f"Head(5) :\n{df.head().to_string()}")
    print(f"Describe :\n{df.describe(percentiles=[.25,.5,.75,.95,.99]).to_string()}")
    print(f"Endpoints    : {sorted(df['endpoint'].unique())}")
    print(f"Status codes : {sorted(df['status_code'].unique())}")
    print(f"Manquants    : {df.isnull().sum().sum()}")
    print(f"Doublons     : {df.duplicated().sum()}")
    return df


def section2_latency(df):
    print(f"\n{SEP}\nSECTION 2 — Distribution de la latence\n{SEP}")
    rt = df["response_time_ms"]
    stats = dict(mean=rt.mean(), median=rt.median(), std=rt.std(),
                 min=rt.min(), max=rt.max(), p25=rt.quantile(.25),
                 p75=rt.quantile(.75), p95=rt.quantile(.95), p99=rt.quantile(.99))
    for k, v in stats.items():
        print(f"  {k:<8}: {v:>10.2f} ms")

    fig, ax = plt.subplots()
    ax.hist(rt, bins=100, color="steelblue", edgecolor="white", linewidth=.3)
    ax.axvline(stats["median"], color="orange", linestyle="--", label=f"Médiane {stats['median']:.1f}ms")
    ax.axvline(stats["p95"],    color="red",    linestyle="--", label=f"P95 {stats['p95']:.0f}ms")
    ax.set(title="Distribution latence (linéaire)", xlabel="ms", ylabel="requêtes")
    ax.legend(); save(fig, "eda_01_latence_hist.png")

    fig, ax = plt.subplots()
    ax.hist(rt, bins=100, color="steelblue", edgecolor="white", linewidth=.3)
    ax.set_yscale("log")
    ax.axvline(stats["median"], color="orange", linestyle="--", label=f"Médiane {stats['median']:.1f}ms")
    ax.axvline(stats["p95"],    color="red",    linestyle="--", label=f"P95 {stats['p95']:.0f}ms")
    ax.set(title="Distribution latence (log Y — bimodalité)", xlabel="ms", ylabel="requêtes (log)")
    ax.legend(); save(fig, "eda_02_latence_hist_log.png")

    order = sorted(df["endpoint"].unique())
    fig, ax = plt.subplots(figsize=(11, 5))
    sns.boxplot(data=df, x="endpoint", y="response_time_ms", order=order, palette="muted", ax=ax, fliersize=2)
    ax.set(title="Boxplot latence par endpoint"); ax.tick_params(axis="x", rotation=20)
    save(fig, "eda_03_boxplot_endpoint.png")

    fig, ax = plt.subplots(figsize=(11, 5))
    sns.violinplot(data=df, x="endpoint", y="response_time_ms", order=order, palette="muted", inner="quartile", ax=ax)
    ax.set(title="Violin plot latence par endpoint"); ax.tick_params(axis="x", rotation=20)
    save(fig, "eda_04_violin_endpoint.png")


def section3_errors(df):
    print(f"\n{SEP}\nSECTION 3 — Distribution des erreurs\n{SEP}")
    error_rate = round((~df["success"]).mean() * 100, 2)
    sc_counts  = df["status_code"].value_counts().sort_index()
    print(f"Taux d'erreur global : {error_rate}%\n{sc_counts.to_string()}")

    fig, ax = plt.subplots(figsize=(7, 7))
    colors = {200: "#4caf50", 500: "#f44336", 504: "#ff9800"}
    ax.pie(sc_counts.values, labels=[f"HTTP {c}" for c in sc_counts.index],
           autopct="%1.1f%%", colors=[colors.get(int(c), "gray") for c in sc_counts.index],
           startangle=140, wedgeprops={"edgecolor": "white", "linewidth": 1.5})
    ax.set_title(f"Répartition codes HTTP (n={len(df):,})")
    save(fig, "eda_05_pie_status_codes.png")

    err_by_ep = df.groupby("endpoint")["success"].apply(lambda s: round((~s).mean()*100, 2)).sort_values(ascending=False)
    print(f"Taux erreur par endpoint :\n{err_by_ep.to_string()}")
    fig, ax = plt.subplots()
    bars = ax.bar(err_by_ep.index, err_by_ep.values, color=sns.color_palette("muted", len(err_by_ep)))
    ax.axhline(error_rate, color="red", linestyle="--", label=f"Moyenne {error_rate}%")
    ax.bar_label(bars, fmt="%.1f%%", padding=3, fontsize=9)
    ax.set(title="Taux d'erreur par endpoint (%)", ylabel="%"); ax.tick_params(axis="x", rotation=20); ax.legend()
    save(fig, "eda_06_error_rate_by_endpoint.png")

    df2 = df.set_index("timestamp").sort_index()
    error_ts = df2["success"].resample("5s").apply(lambda s: round((~s).mean()*100, 2) if len(s) else 0)
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(error_ts.index, error_ts.values, color="tomato", linewidth=1.2)
    ax.axhline(error_rate, color="red", linestyle="--", alpha=.7, label=f"Moyenne {error_rate}%")
    ax.fill_between(error_ts.index, error_ts.values, alpha=.2, color="tomato")
    ax.set(title="Taux d'erreur / 5s", ylabel="%")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S")); ax.tick_params(axis="x", rotation=30); ax.legend()
    save(fig, "eda_07_error_rate_timeseries.png")


def section4_temporal(df):
    print(f"\n{SEP}\nSECTION 4 — Analyse temporelle\n{SEP}")
    df2 = df.set_index("timestamp").sort_index()
    lat_ts = df2["response_time_ms"].resample("5s").mean()
    thr_ts = df2["response_time_ms"].resample("5s").count() / 5
    cv = round(thr_ts.std() / thr_ts.mean() * 100, 1)
    print(f"Latence moy 5s : {lat_ts.min():.1f}ms – {lat_ts.max():.1f}ms")
    print(f"Throughput moy : {thr_ts.mean():.1f} req/s  |  CV={cv}% → {'stable' if cv < 20 else 'variable'}")

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(lat_ts.index, lat_ts.values, color="steelblue", linewidth=1.2)
    ax.fill_between(lat_ts.index, lat_ts.values, alpha=.2, color="steelblue")
    ax.set(title="Latence moyenne / 5s", ylabel="ms")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S")); ax.tick_params(axis="x", rotation=30)
    save(fig, "eda_08_latency_timeseries.png")

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.bar(thr_ts.index, thr_ts.values, width=0.003, color="mediumseagreen", alpha=.8)
    ax.axhline(thr_ts.mean(), color="darkgreen", linestyle="--", label=f"Moy {thr_ts.mean():.1f} req/s")
    ax.set(title="Throughput / 5s (req/s)", ylabel="req/s")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M:%S")); ax.tick_params(axis="x", rotation=30); ax.legend()
    save(fig, "eda_09_throughput_timeseries.png")

    pivot = (df.assign(window=df["timestamp"].dt.floor("5s"))
               .groupby(["endpoint", "window"])["response_time_ms"].mean()
               .unstack("window"))
    if pivot.shape[1] > 20:
        pivot = pivot.iloc[:, ::pivot.shape[1]//20]
    pivot.columns = [c.strftime("%H:%M:%S") for c in pivot.columns]
    fig, ax = plt.subplots(figsize=(14, 4))
    sns.heatmap(pivot, ax=ax, cmap="YlOrRd", linewidths=.3, cbar_kws={"label": "ms"})
    ax.set(title="Heatmap latence — endpoint × temps"); ax.tick_params(axis="x", rotation=45)
    save(fig, "eda_10_heatmap_endpoint_time.png")


def section5_correlations(df):
    print(f"\n{SEP}\nSECTION 5 — Corrélations\n{SEP}")
    df2 = df.copy()
    df2["success_int"] = df2["success"].astype(int)
    corr = df2[["response_time_ms", "status_code", "success_int"]].corr()
    print(f"Corrélation :\n{corr.to_string()}")
    print(f"\nLatence par status_code :\n{df2.groupby('status_code')['response_time_ms'].describe(percentiles=[.5,.95]).to_string()}")

    fig, ax = plt.subplots(figsize=(6, 5))
    sns.heatmap(corr, annot=True, fmt=".3f", cmap="coolwarm", vmin=-1, vmax=1, ax=ax, linewidths=.5)
    ax.set_title("Corrélation latence / status_code / success"); save(fig, "eda_11_correlation_heatmap.png")

    fig, ax = plt.subplots()
    for val, grp in df2.groupby("success"):
        ax.scatter(grp.index, grp["response_time_ms"], alpha=.15, s=4,
                   color="steelblue" if val else "tomato", label=f"success={val}")
    ax.set(title="Scatter response_time_ms vs success", xlabel="index", ylabel="ms"); ax.legend(markerscale=4)
    save(fig, "eda_12_scatter_rt_vs_success.png")

    sc_order = sorted(df2["status_code"].unique())
    pal = {k: v for k, v in zip(sc_order, ["#4caf50", "#f44336", "#ff9800"])}
    fig, ax = plt.subplots()
    sns.boxplot(data=df2, x="status_code", y="response_time_ms", order=sc_order,
                palette=pal, hue="status_code", legend=False, ax=ax, fliersize=2)
    ax.set(title="Boxplot latence par status_code\n(200=bimodale ; 500/504=erreur directe)", xlabel="status", ylabel="ms")
    save(fig, "eda_13_boxplot_rt_by_status.png")


def section6_report(df):
    print(f"\n{SEP}\nSECTION 6 — Rapport EDA\n{SEP}")
    missing = df.isnull().sum().sum()
    dupes   = df.duplicated().sum()
    error_rate   = round((~df["success"]).mean() * 100, 2)
    anomaly_pct  = round((df["response_time_ms"] > 500).mean() * 100, 2)
    contamination= round(anomaly_pct / 100, 2)
    print(f"""
=== RAPPORT EDA ===
Données propres        : {"oui" if missing == 0 and dupes == 0 else "non"}
Valeurs manquantes     : {missing}
Doublons               : {dupes}
Distribution latence   : bimodale (normal ~3ms / chaos ~1500-3000ms)
Taux d'erreur global   : {error_rate}%
  HTTP 200 : {round(df[df.status_code==200].shape[0]/len(df)*100,1)}%
  HTTP 500 : {round(df[df.status_code==500].shape[0]/len(df)*100,1)}%
  HTTP 504 : {round(df[df.status_code==504].shape[0]/len(df)*100,1)}%
Taux d'anomalie estimé : ~{anomaly_pct}% (response_time_ms > 500ms)
Contamination ML       : {contamination}
Total requêtes         : {len(df):,}
Durée de collecte      : {str(df['timestamp'].max() - df['timestamp'].min()).split('.')[0]}
=== FIN RAPPORT ===
""")


if __name__ == "__main__":
    print("\n" + "═"*60)
    print("  EDA — AI-Powered API Monitoring Platform")
    print("═"*60)
    df = section1_load(CSV_PATH)
    section2_latency(df)
    section3_errors(df)
    section4_temporal(df)
    section5_correlations(df)
    section6_report(df)
    print(f"\n{SEP}\nGraphiques dans : {PLOTS_DIR.resolve()}\n{SEP}")
