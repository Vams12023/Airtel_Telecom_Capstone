
import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd


def chart_city_bar(tickets):

    metro_cities = [
        "Bengaluru",
        "Delhi",
        "Hyderabad",
        "Mumbai"
    ]

    city_data = tickets[
        tickets["city"].isin(metro_cities)
    ]

    city_means = (
        city_data.groupby("city")["resolution_hours"]
        .mean()
        .reindex(metro_cities)
    )

    fig, ax = plt.subplots(figsize=(9, 5))

    city_means.plot(
        kind="bar",
        ax=ax
    )

    ax.set_title(
        f"{city_means.idxmax()} has the longest average resolution time "
        f"({city_means.max():.2f} hours)"
    )
    ax.set_xlabel("City")
    ax.set_ylabel("Average Resolution Hours")
    ax.set_ylim(bottom=0)

    return fig


def chart_resolution_hist(tickets):

    fig, ax = plt.subplots(figsize=(9, 5))

    ax.hist(
        tickets["resolution_hours"].dropna(),
        bins=20
    )

    ax.set_title(
        f"Mean resolution time ({tickets['resolution_hours'].mean():.2f}h) "
        f"vs median ({tickets['resolution_hours'].median():.2f}h)"
    )
    ax.set_xlabel("Resolution Hours")
    ax.set_ylabel("Number of Tickets")

    return fig


def chart_corr_heatmap(features):

    numeric_features = features.select_dtypes(
        include="number"
    )

    correlation = numeric_features.corr()

    fig, ax = plt.subplots(figsize=(10, 8))

    image = ax.imshow(
        correlation,
        aspect="auto"
    )

    pairs = correlation.where(
        ~pd.DataFrame(
            __import__("numpy").eye(len(correlation), dtype=bool),
            index=correlation.index,
            columns=correlation.columns
        )
    ).stack()

    strongest = pairs.abs().idxmax()
    value = pairs.loc[strongest]

    ax.set_title(
        f"{strongest[0]} vs {strongest[1]}: r = {value:.2f}"
    )
    ax.set_xticks(range(len(correlation.columns)))
    ax.set_yticks(range(len(correlation.columns)))

    ax.set_xticklabels(
        correlation.columns,
        rotation=90
    )

    ax.set_yticklabels(correlation.columns)

    fig.colorbar(image, ax=ax)

    fig.tight_layout()

    return fig
