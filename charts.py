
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

    ax.set_title("Average Resolution Time by City 2026")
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

    ax.set_title("Distribution of Ticket Resolution Hours 2026")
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

    ax.set_title("Subscriber Feature Correlation Matrix 2026")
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
