
# ============================================================
# AEON Mall Binh Duong Canary
# Marketing Strategy Analytics Dashboard
# ============================================================

from pathlib import Path

import streamlit as st
import pandas as pd
import numpy as np
import statsmodels.api as sm
import plotly.express as px
import plotly.graph_objects as go


# ============================================================
# 0. PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="AEON Mall | Marketing Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>

.block-container {
    max-width: 1500px;
    padding-top: 2rem;
    padding-bottom: 2rem;
}

[data-testid="stMetric"] {
    border: 1px solid rgba(128, 128, 128, 0.25);
    padding: 18px;
    border-radius: 12px;
}

.stTabs [data-baseweb="tab-list"] {
    gap: 20px;
}

.stTabs [data-baseweb="tab"] {
    height: 55px;
    font-size: 16px;
    font-weight: 600;
}

.stTabs [aria-selected="true"] {
    color: #A52978;
}

.stTabs [data-baseweb="tab-highlight"] {
    background-color: #A52978;
}

</style>
""", unsafe_allow_html=True)


# ============================================================
# 1. CONSTANTS AND BUSINESS ASSUMPTIONS
# ============================================================

MODES = [
    "No visit",
    "Private car",
    "Taxi/GrabCar",
    "Motorbike",
    "Other"
]

STRATEGIES = ["Baseline", "A", "B", "C"]

OFFERS = {
    "Baseline": "No new offer",
    "A": "Learning + family dinner",
    "B": "Midweek family stock-up",
    "C": "Cool evening walk"
}

DAYS = [
    "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday", "Sunday"
]

COLORS = {
    "Baseline": "#9CA3AF",
    "A": "#A52978",
    "B": "#2563EB",
    "C": "#0D9488"
}

MODE_COLORS = {
    "No visit": "#D1D5DB",
    "Private car": "#A52978",
    "Taxi/GrabCar": "#8B5CF6",
    "Motorbike": "#0D9488",
    "Other": "#F59E0B"
}

FEATURES = [
    "distance10",
    "car_owner",
    "children",
    "group_size",
    "learning_interest",
    "stockup_interest",
    "cool_interest",
    "friday",
    "saturday",
    "sunday",
    "A",
    "B",
    "C"
]

# Business assumptions from the notebook

weeks = 12
multiplier = 10
scale = weeks * multiplier

spend_per_group = 240_000
margin = 0.26
budget_m = 300

footfall_target = 10
car_share_target = 0.25

car_capacity = 1000
bike_capacity = 6000
parking_limit = 0.90

# Fixed cost and weekly contact cost per household

costs = {
    "Baseline": (0, 0),
    "A": (75_000_000, 400),
    "B": (55_000_000, 300),
    "C": (35_000_000, 150)
}


# ============================================================
# 2. LOAD DATA
# ============================================================

@st.cache_data
def load_data():

    folder = Path(__file__).resolve().parent

    paths = [
        folder / "aeon_customers_experiment.csv",
        folder / "aeon_customers_experiment(1).csv"
    ]

    for path in paths:
        if path.exists():
            return pd.read_csv(path)

    raise FileNotFoundError(
        "Place aeon_customers_experiment.csv "
        "in the same folder as aeon_dashboard.py."
    )


try:
    df = load_data()
except FileNotFoundError as e:
    st.error(str(e))
    st.stop()


required_columns = FEATURES + [
    "household_id",
    "distance_km",
    "campaign",
    "choice",
    "day",
    "mon_thu"
]

missing = set(required_columns) - set(df.columns)

if missing:
    st.error(f"Missing columns: {sorted(missing)}")
    st.stop()

if df[required_columns].isna().any().any():
    st.error("Missing values detected in required columns.")
    st.stop()

if set(df["choice"].unique()) != set(range(5)):
    st.error("Expected choice codes 0, 1, 2, 3 and 4.")
    st.stop()


df["mode"] = df["choice"].map(dict(enumerate(MODES)))

df["day_name"] = df["day"].map(dict(enumerate(DAYS)))

df["visited"] = (df["choice"] != 0).astype(int)

df["day_type"] = np.where(
    df["mon_thu"] == 1,
    "Monday–Thursday",
    "Friday–Sunday"
)

# Household-level data: one row per household

household = df.drop_duplicates("household_id").copy()

n_households = household["household_id"].nunique()

offer_days = df["mon_thu"] == 1


# ============================================================
# 3. MULTINOMIAL LOGIT MODEL
#    Following Section 2 of the notebook
# ============================================================

@st.cache_resource(show_spinner="Estimating multinomial logit model...")
def estimate_model(data):

    y = data["choice"]

    X = data[FEATURES].astype(float)

    X = sm.add_constant(X)

    model = sm.MNLogit(y, X).fit(
        disp=False,
        maxiter=100
    )

    return X, model


X, model = estimate_model(df)

if not model.mle_retvals.get("converged", False):
    st.error("The multinomial logit model did not converge.")
    st.stop()

coef = model.params.copy()
coef.columns = MODES[1:]

pvalues = model.pvalues.copy()
pvalues.columns = MODES[1:]

std_errors = model.bse.copy()
std_errors.columns = MODES[1:]

fitted = model.predict(X)
fitted.columns = MODES


# ============================================================
# 4. MARKETING STRATEGY SIMULATION
#    Following Section 3 of the notebook
# ============================================================

# Baseline: no marketing campaign

X_base = X.copy()

X_base["A"] = 0
X_base["B"] = 0
X_base["C"] = 0

p_base = model.predict(X_base)
p_base.columns = MODES


# Strategy A

X_A = X_base.copy()
X_A.loc[offer_days, "A"] = 1

p_A = model.predict(X_A)
p_A.columns = MODES


# Strategy B

X_B = X_base.copy()
X_B.loc[offer_days, "B"] = 1

p_B = model.predict(X_B)
p_B.columns = MODES


# Strategy C

X_C = X_base.copy()
X_C.loc[offer_days, "C"] = 1

p_C = model.predict(X_C)
p_C.columns = MODES


probabilities = {
    "Baseline": p_base,
    "A": p_A,
    "B": p_B,
    "C": p_C
}


# Average predicted choice probabilities
# Monday–Thursday only

comparison = pd.DataFrame({
    "Baseline": p_base.loc[offer_days].mean() * 100,
    "A": p_A.loc[offer_days].mean() * 100,
    "B": p_B.loc[offer_days].mean() * 100,
    "C": p_C.loc[offer_days].mean() * 100
})


visit_rate = 100 - comparison.loc["No visit"]

simulation = pd.DataFrame({
    "Visit rate (%)": visit_rate
})

simulation["Change (pp)"] = (
    visit_rate - visit_rate["Baseline"]
)

simulation["Expected visits"] = (
    visit_rate / 100 * offer_days.sum()
)


# ============================================================
# 5. STRATEGY EVALUATION
#    Following Section 4 of the notebook
# ============================================================

t = pd.DataFrame(index=STRATEGIES)

size = df["group_size"]

for strategy, p in probabilities.items():

    visit = 1 - p["No visit"]

    people = visit * size

    car_people = (
        p["Private car"] + p["Taxi/GrabCar"]
    ) * size

    # Expected Monday–Thursday visitor-people

    t.loc[strategy, "weekday_visitors"] = (
        people[offer_days].sum() * scale
    )

    # Expected group visits across all seven days

    t.loc[strategy, "groups"] = (
        visit.sum() * scale
    )

    # Car-arrival share across all seven days

    t.loc[strategy, "car_share_pct"] = (
        car_people.sum() / people.sum() * 100
    )

    # Expected motorbike visitor-people

    t.loc[strategy, "bike_people"] = (
        (p["Motorbike"] * size).sum() * scale
    )

    # Campaign costs in million VND

    fixed, contact = costs[strategy]

    t.loc[strategy, "cost_m"] = (
        fixed + contact * n_households * scale
    ) / 1e6

    # Parking requirements

    daily_cars = (
        p["Private car"]
        .groupby(df["day"])
        .sum()
    )

    daily_bikes = (
        p["Motorbike"] * np.ceil(size / 2)
    ).groupby(df["day"]).sum()

    t.loc[strategy, "car_occupancy"] = (
        daily_cars.max()
        * multiplier * 1.5 / 12 * 2
    )

    t.loc[strategy, "bike_occupancy"] = (
        daily_bikes.max()
        * multiplier * 1.5 / 12 * 2
    )


base = t.loc["Baseline"].copy()


# Footfall growth

t["footfall_growth_pct"] = (
    t["weekday_visitors"]
    / base["weekday_visitors"] - 1
) * 100


# Car-arrival visitor share change

t["car_delta_pp"] = (
    t["car_share_pct"] - base["car_share_pct"]
)


# Incremental tenant contribution

extra_groups = t["groups"] - base["groups"]

t["net_contribution_m"] = (
    extra_groups * spend_per_group * margin / 1e6
    - t["cost_m"]
)


# Motorbike visitor growth

t["bike_growth_pct"] = (
    t["bike_people"] / base["bike_people"] - 1
) * 100


# Parking occupancy percentages

t["car_parking_pct"] = (
    t["car_occupancy"] / car_capacity * 100
)

t["bike_parking_pct"] = (
    t["bike_occupancy"] / bike_capacity * 100
)


# ============================================================
# 6. DECISION CRITERIA
# ============================================================

checks = pd.DataFrame({

    "Footfall": (
        t["footfall_growth_pct"] >= footfall_target
    ),

    "Car share": (
        t["car_delta_pp"] >= car_share_target
    ),

    "Budget": (
        t["cost_m"] <= budget_m
    ),

    "Contribution": (
        t["net_contribution_m"] > 0
    ),

    "Motorbike visitors": (
        t["bike_people"] >= base["bike_people"] - 1e-7
    ),

    "Parking": (
        (t["car_occupancy"] <= car_capacity * parking_limit)
        &
        (t["bike_occupancy"] <= bike_capacity * parking_limit)
    )
})


t["qualifies"] = checks.all(axis=1)

t.loc["Baseline", "qualifies"] = False

eligible = t.loc[t["qualifies"]]

if len(eligible) > 0:
    winner = eligible["net_contribution_m"].idxmax()
else:
    winner = None


# ============================================================
# 7. VISUALIZATION FUNCTIONS
# ============================================================

def show_chart(fig, height=350):

    fig.update_layout(
        height=height,
        margin=dict(l=20, r=20, t=55, b=20),
        font=dict(size=13),
        legend_title_text="",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)"
    )

    st.plotly_chart(
        fig,
        use_container_width=True
    )


def strategy_bar(
    series,
    title,
    ylabel,
    target=None,
    target_label="Target"
):

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=series.index,
            y=series.values,
            marker_color=[
                COLORS[s] for s in series.index
            ],
            text=[
                f"{v:,.2f}" for v in series.values
            ],
            textposition="outside",
            cliponaxis=False
        )
    )

    if target is not None:

        fig.add_hline(
            y=target,
            line_dash="dash",
            line_color="#D97706",
            annotation_text=target_label,
            annotation_position="top left"
        )

    fig.update_layout(
        title=title,
        xaxis_title="Strategy",
        yaxis_title=ylabel
    )

    show_chart(fig)


# ============================================================
# 8. DASHBOARD HEADER
# ============================================================

st.title("AEON Mall | Marketing Analytics")

st.caption(
    "Binh Duong Canary · Customer Choice Modeling "
    "· Marketing Strategy Optimization"
)

st.markdown("""
**Business objective:** Increase Monday–Thursday footfall
and the share of visitors arriving by car while meeting
financial and operational constraints.
""")

st.divider()


# ============================================================
# 9. CREATE FOUR TABS
# ============================================================

tab1, tab2, tab3, tab4 = st.tabs([
    "01 · Customer EDA",
    "02 · Multinomial Logit",
    "03 · Marketing Strategies & Results",
    "04 · Final Decision & Targets"
])


# ============================================================
# TAB 1. CUSTOMER EXPLORATORY DATA ANALYSIS
# ============================================================

with tab1:

    st.header("Customer Exploratory Data Analysis")

    st.caption(
        "Randomized pilot experiment: observed customer "
        "characteristics and daily shopping behavior."
    )

    # --------------------------------------------------------
    # Customer filters within the tab
    # --------------------------------------------------------

    selected_groups = st.multiselect(
        "Experimental groups",
        options=STRATEGIES,
        default=STRATEGIES
    )

    d = df[df["campaign"].isin(selected_groups)].copy()

    h = d.drop_duplicates("household_id").copy()

    if d.empty:

        st.info("Select at least one experimental group.")

    else:

        # ----------------------------------------------------
        # Customer KPI cards
        # ----------------------------------------------------

        weekly_reach = (
            d.groupby("household_id")["visited"]
            .max()
            .mean() * 100
        )

        c1, c2, c3, c4, c5 = st.columns(5)

        c1.metric(
            "Households",
            f"{len(h):,}"
        )

        c2.metric(
            "Observations",
            f"{len(d):,}"
        )

        c3.metric(
            "Weekly household reach",
            f"{weekly_reach:.1f}%"
        )

        c4.metric(
            "Average distance",
            f"{h['distance_km'].mean():.2f} km"
        )

        c5.metric(
            "Daily visit rate",
            f"{d['visited'].mean() * 100:.1f}%"
        )

        st.divider()

        # ----------------------------------------------------
        # Household characteristics
        # ----------------------------------------------------

        st.subheader("Customer characteristics")

        col1, col2 = st.columns(2)

        with col1:

            fig = px.histogram(
                h,
                x="distance_km",
                nbins=30,
                title="Distance from AEON Mall",
                color_discrete_sequence=["#A52978"],
                labels={
                    "distance_km": "Distance (km)"
                }
            )

            fig.update_yaxes(title="Households")

            show_chart(fig)

        with col2:

            profile = h[[
                "car_owner",
                "children",
                "learning_interest",
                "stockup_interest",
                "cool_interest"
            ]].mean() * 100

            profile.index = [
                "Car ownership",
                "Children",
                "Learning interest",
                "Stock-up interest",
                "Cool environment interest"
            ]

            fig = px.bar(
                x=profile.values,
                y=profile.index,
                orientation="h",
                title="Household characteristics",
                labels={
                    "x": "Share of households (%)",
                    "y": ""
                },
                color_discrete_sequence=["#A52978"]
            )

            fig.update_traces(
                text=[
                    f"{v:.1f}%" for v in profile.values
                ],
                textposition="outside"
            )

            fig.update_xaxes(range=[0, 110])

            show_chart(fig)

        col1, col2 = st.columns(2)

        with col1:

            group_size = (
                h["group_size"]
                .value_counts()
                .sort_index()
            )

            fig = px.bar(
                x=group_size.index,
                y=group_size.values,
                title="Household group size",
                labels={
                    "x": "Group size",
                    "y": "Households"
                },
                color_discrete_sequence=["#0D9488"]
            )

            show_chart(fig)

        with col2:

            allocation = (
                h["campaign"]
                .value_counts()
                .reindex(STRATEGIES, fill_value=0)
            )

            fig = px.bar(
                x=allocation.index,
                y=allocation.values,
                color=allocation.index,
                color_discrete_map=COLORS,
                title="Experimental group assignment",
                labels={
                    "x": "Campaign",
                    "y": "Households",
                    "color": "Campaign"
                }
            )

            show_chart(fig)

        st.divider()

        # ----------------------------------------------------
        # Customer visiting behavior
        # ----------------------------------------------------

        st.subheader("Observed visiting behavior")

        col1, col2 = st.columns(2)

        with col1:

            daily = (
                d.groupby("day")["visited"]
                .mean()
                .reindex(range(7)) * 100
            )

            fig = px.bar(
                x=DAYS,
                y=daily.values,
                title="Observed daily visit rate",
                labels={
                    "x": "Day",
                    "y": "Visit rate (%)"
                },
                color_discrete_sequence=["#2563EB"]
            )

            fig.update_traces(
                text=[
                    f"{v:.1f}%" for v in daily.values
                ],
                textposition="outside"
            )

            show_chart(fig)

        with col2:

            visitors = d[d["visited"] == 1]

            mode_counts = (
                visitors["mode"]
                .value_counts()
                .reindex(MODES[1:], fill_value=0)
            )

            if mode_counts.sum() > 0:

                fig = px.pie(
                    names=mode_counts.index,
                    values=mode_counts.values,
                    title="Transportation mode among group visits",
                    color=mode_counts.index,
                    color_discrete_map=MODE_COLORS,
                    hole=0.55
                )

                fig.update_traces(
                    textinfo="percent+label"
                )

                show_chart(fig)

            else:

                st.info("No visits in the selected groups.")

        col1, col2 = st.columns(2)

        with col1:

            observed_campaign = (
                d[d["mon_thu"] == 1]
                .groupby("campaign")["visited"]
                .mean() * 100
            ).reindex(selected_groups)

            fig = px.bar(
                x=observed_campaign.index,
                y=observed_campaign.values,
                color=observed_campaign.index,
                color_discrete_map=COLORS,
                title="Mon–Thu observed visit rate by campaign",
                labels={
                    "x": "Campaign",
                    "y": "Visit rate (%)"
                }
            )

            show_chart(fig)

        with col2:

            daily_campaign = (
                d.groupby(
                    ["day", "campaign"]
                )["visited"]
                .mean()
                .mul(100)
                .reset_index()
            )

            daily_campaign["Day"] = (
                daily_campaign["day"]
                .map(dict(enumerate(DAYS)))
            )

            fig = px.line(
                daily_campaign,
                x="Day",
                y="visited",
                color="campaign",
                markers=True,
                color_discrete_map=COLORS,
                category_orders={"Day": DAYS},
                title="Daily visit rate by experimental group",
                labels={
                    "visited": "Visit rate (%)",
                    "campaign": "Campaign"
                }
            )

            show_chart(fig)

        st.divider()

        # ----------------------------------------------------
        # Individual customer analysis
        # ----------------------------------------------------

        st.subheader("Individual household analysis")

        customer_id = st.selectbox(
            "Select household ID",
            sorted(h["household_id"].unique())
        )

        customer = d[
            d["household_id"] == customer_id
        ].copy()

        customer_profile = customer.iloc[0]

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Distance",
            f"{customer_profile['distance_km']:.2f} km"
        )

        c2.metric(
            "Group size",
            int(customer_profile["group_size"])
        )

        c3.metric(
            "Car owner",
            "Yes" if customer_profile["car_owner"] else "No"
        )

        c4.metric(
            "Assigned campaign",
            customer_profile["campaign"]
        )

        st.dataframe(
            customer[[
                "household_id",
                "day_name",
                "choice",
                "mode",
                "campaign",
                "A",
                "B",
                "C"
            ]],
            hide_index=True,
            use_container_width=True
        )

        with st.expander("View customer dataset"):

            st.dataframe(
                d,
                use_container_width=True,
                hide_index=True
            )

    st.caption(
        "The filters in this tab affect EDA only. "
        "The model uses the complete experimental dataset."
    )


# ============================================================
# TAB 2. MULTINOMIAL LOGIT MODEL
# ============================================================

with tab2:

    st.header("Multinomial Logit Model")

    st.markdown("""
    The model estimates the probability that a household
    chooses one of five alternatives on a given day.

    **Reference alternative:** No visit (choice = 0).
    """)

    st.latex(
        r"P_{ij}="
        r"\frac{\exp(Z_{ij})}"
        r"{\sum_{k=0}^{4}\exp(Z_{ik})}"
    )

    st.latex(
        r"Z_{ij}=\beta_{0j}+\sum_m\beta_{mj}X_{im},"
        r"\qquad Z_{i0}=0"
    )

    # --------------------------------------------------------
    # Model specification
    # --------------------------------------------------------

    with st.expander("Model specification"):

        st.code("""
y = df['choice']

X = df[[
    'distance10', 'car_owner', 'children', 'group_size',
    'learning_interest', 'stockup_interest', 'cool_interest',
    'friday', 'saturday', 'sunday', 'A', 'B', 'C'
]]

X = sm.add_constant(X)

model = sm.MNLogit(y, X).fit()
        """, language="python")

    # --------------------------------------------------------
    # Model statistics
    # --------------------------------------------------------

    c1, c2, c3, c4 = st.columns(4)

    c1.metric(
        "Observations",
        f"{int(model.nobs):,}"
    )

    c2.metric(
        "McFadden pseudo R²",
        f"{model.prsquared:.4f}"
    )

    c3.metric(
        "Log-likelihood",
        f"{model.llf:,.2f}"
    )

    c4.metric(
        "AIC",
        f"{model.aic:,.2f}"
    )

    st.divider()

    # --------------------------------------------------------
    # Estimation results
    # --------------------------------------------------------

    st.subheader("Estimation results")

    col1, col2 = st.columns(2)

    with col1:

        st.markdown("**Estimated coefficients**")

        st.dataframe(
            coef.round(4),
            use_container_width=True
        )

    with col2:

        st.markdown("**P-values**")

        st.dataframe(
            pvalues.round(4),
            use_container_width=True
        )

    # --------------------------------------------------------
    # Coefficient heatmap
    # --------------------------------------------------------

    st.subheader("Coefficient visualization")

    selected_variables = st.multiselect(
        "Select explanatory variables",
        options=FEATURES,
        default=FEATURES
    )

    if selected_variables:

        heatmap = coef.loc[selected_variables]

        fig = go.Figure(
            go.Heatmap(
                z=heatmap.values,
                x=heatmap.columns,
                y=heatmap.index,
                colorscale="RdBu",
                zmid=0,
                text=np.round(heatmap.values, 3),
                texttemplate="%{text}",
                colorbar=dict(
                    title="Coefficient"
                )
            )
        )

        fig.update_layout(
            title="Estimated coefficients relative to No visit"
        )

        show_chart(fig, height=550)

    # --------------------------------------------------------
    # Campaign coefficients and confidence intervals
    # --------------------------------------------------------

    st.subheader("Estimated campaign effects")

    coefficient_rows = []

    for strategy in ["A", "B", "C"]:

        for mode in MODES[1:]:

            b = coef.loc[strategy, mode]

            se = std_errors.loc[strategy, mode]

            coefficient_rows.append({
                "Campaign": strategy,
                "Mode": mode,
                "Coefficient": b,
                "CI": 1.96 * se,
                "p-value": pvalues.loc[strategy, mode]
            })

    campaign_coef = pd.DataFrame(coefficient_rows)

    fig = px.scatter(
        campaign_coef,
        x="Coefficient",
        y="Mode",
        color="Campaign",
        error_x="CI",
        color_discrete_map=COLORS,
        hover_data=["p-value"],
        title="Campaign coefficients with 95% confidence intervals"
    )

    fig.add_vline(
        x=0,
        line_dash="dash",
        line_color="gray"
    )

    fig.update_traces(marker_size=12)

    show_chart(fig, height=400)

    st.caption(
        "Coefficients measure changes in log probability "
        "ratios relative to No visit. They do not directly "
        "measure percentage-point changes in choice probability."
    )

    # --------------------------------------------------------
    # Observed versus predicted shares
    # --------------------------------------------------------

    st.subheader("Observed versus predicted choice shares")

    observed = (
        df["choice"]
        .value_counts(normalize=True)
        .reindex(range(5), fill_value=0)
        .values * 100
    )

    predicted = fitted.mean().values * 100

    fit_comparison = pd.DataFrame({
        "Choice": MODES,
        "Observed": observed,
        "Predicted": predicted
    })

    fit_long = fit_comparison.melt(
        id_vars="Choice",
        var_name="Series",
        value_name="Share"
    )

    fig = px.bar(
        fit_long,
        x="Choice",
        y="Share",
        color="Series",
        barmode="group",
        title="Observed and fitted choice shares",
        labels={
            "Share": "Choice share (%)"
        }
    )

    show_chart(fig)

    st.caption(
        "These are in-sample fitted probabilities, "
        "not an out-of-sample prediction test."
    )

    # --------------------------------------------------------
    # Full model summary
    # --------------------------------------------------------

    with st.expander("Full regression summary"):

        st.text(model.summary().as_text())

    with st.expander("Interpretation and model limitations"):

        st.markdown("""
        - The model is estimated using all household-day observations.
        - No visit is the reference alternative.
        - Monday–Thursday is the reference day category.
        - Campaign A, B and C represent active marketing offers.
        - Standard errors follow the original notebook and are
          not clustered by household.
        - Multinomial logit assumes independence of irrelevant
          alternatives (IIA).
        - The observed and predicted aggregate shares are
          in-sample results.
        """)


# ============================================================
# TAB 3. MARKETING STRATEGIES AND RESULTS
# ============================================================

with tab3:

    st.header("Marketing Strategies & Results")

    st.markdown("""
    The estimated multinomial logit model is used to simulate
    four alternative marketing strategies.

    Each scenario is applied to all households separately.
    Customer characteristics and days remain unchanged.

    Campaigns are active only from Monday to Thursday.
    The model is not re-estimated.
    """)

    # --------------------------------------------------------
    # Campaign descriptions and predicted visit rates
    # --------------------------------------------------------

    cards = st.columns(4)

    for col, strategy in zip(cards, STRATEGIES):

        with col:

            with st.container(border=True):

                st.subheader(strategy)

                st.markdown(f"**{OFFERS[strategy]}**")

                delta = (
                    None if strategy == "Baseline"
                    else f"{simulation.loc[strategy, 'Change (pp)']:+.2f} pp"
                )

                st.metric(
                    "Predicted Mon–Thu visit rate",
                    f"{simulation.loc[strategy, 'Visit rate (%)']:.2f}%",
                    delta
                )

    st.divider()

    # --------------------------------------------------------
    # Simulation design
    # --------------------------------------------------------

    with st.expander("How the campaign simulation works"):

        st.markdown("""
        First, construct the baseline by setting all
        campaign indicators equal to zero.

        Then activate one campaign at a time for all
        Monday–Thursday observations.
        """)

        st.code("""
X_base = X.copy()

X_base[['A', 'B', 'C']] = 0

offer_days = df['mon_thu'] == 1

X_A = X_base.copy()
X_A.loc[offer_days, 'A'] = 1
p_A = model.predict(X_A)

X_B = X_base.copy()
X_B.loc[offer_days, 'B'] = 1
p_B = model.predict(X_B)

X_C = X_base.copy()
X_C.loc[offer_days, 'C'] = 1
p_C = model.predict(X_C)
        """, language="python")

    # --------------------------------------------------------
    # Choice probabilities
    # --------------------------------------------------------

    st.subheader("Predicted choice probabilities")

    comparison_long = (
        comparison.T
        .rename_axis("Strategy")
        .reset_index()
        .melt(
            id_vars="Strategy",
            var_name="Choice",
            value_name="Probability"
        )
    )

    col1, col2 = st.columns(2)

    with col1:

        fig = px.bar(
            comparison_long,
            x="Strategy",
            y="Probability",
            color="Choice",
            color_discrete_map=MODE_COLORS,
            title="Predicted choice distribution: Monday–Thursday",
            labels={
                "Probability": "Probability (%)"
            }
        )

        fig.update_yaxes(range=[0, 100])

        show_chart(fig)

    with col2:

        strategy_bar(
            simulation["Visit rate (%)"],
            "Predicted Monday–Thursday visit rate",
            "Visit rate (%)"
        )

    st.markdown("**Predicted choice probabilities (%)**")

    st.dataframe(
        comparison.round(2),
        use_container_width=True
    )

    st.markdown("**Expected group visits — pilot-sized rollout**")

    st.dataframe(
        simulation.round(2),
        use_container_width=True
    )

    st.divider()

    # --------------------------------------------------------
    # Predicted daily visit probabilities
    # --------------------------------------------------------

    st.subheader("Predicted daily visit rates")

    daily_results = []

    for strategy, p in probabilities.items():

        daily = (
            (1 - p["No visit"])
            .groupby(df["day"])
            .mean() * 100
        )

        for day, value in daily.items():

            daily_results.append({
                "Day": DAYS[int(day)],
                "Strategy": strategy,
                "Visit rate": value
            })

    daily_results = pd.DataFrame(daily_results)

    fig = px.line(
        daily_results,
        x="Day",
        y="Visit rate",
        color="Strategy",
        markers=True,
        color_discrete_map=COLORS,
        category_orders={"Day": DAYS},
        title="Predicted visit rates across the week",
        labels={
            "Visit rate": "Visit rate (%)"
        }
    )

    show_chart(fig, height=400)

    st.caption(
        "Friday–Sunday predictions are identical across "
        "strategies because all campaign indicators are zero."
    )

    # --------------------------------------------------------
    # Marketing outcomes
    # --------------------------------------------------------

    st.subheader("Impact of marketing strategies")

    col1, col2 = st.columns(2)

    with col1:

        strategy_bar(
            t["footfall_growth_pct"],
            "Monday–Thursday footfall growth",
            "Growth (%)",
            target=footfall_target,
            target_label="Target: 10%"
        )

    with col2:

        strategy_bar(
            t["car_delta_pp"],
            "Car-arrival visitor share change",
            "Percentage points",
            target=car_share_target,
            target_label="Target: +0.25 pp"
        )

    st.caption(
        "Visit rate measures the probability of a household-day "
        "visit. Footfall measures expected visitor-people "
        "after weighting each group visit by group size."
    )


# ============================================================
# TAB 4. FINAL DECISION AND TARGETS
# ============================================================

with tab4:

    st.header("Final Decision & Business Targets")

    # --------------------------------------------------------
    # Recommended strategy
    # --------------------------------------------------------

    if winner is not None:

        st.success(
            f"Recommended strategy: {winner} — {OFFERS[winner]}"
        )

        st.markdown(
            f"Strategy {winner} satisfies all six decision "
            "criteria and generates the highest incremental "
            "tenant contribution among qualifying campaigns."
        )

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Footfall growth",
            f"{t.loc[winner, 'footfall_growth_pct']:.2f}%",
            f"{t.loc[winner, 'footfall_growth_pct'] - footfall_target:+.2f} pp vs target"
        )

        c2.metric(
            "Car share increase",
            f"{t.loc[winner, 'car_delta_pp']:+.2f} pp",
            f"{t.loc[winner, 'car_delta_pp'] - car_share_target:+.2f} pp vs target"
        )

        c3.metric(
            "Campaign cost",
            f"{t.loc[winner, 'cost_m']:,.1f}M VND",
            f"{budget_m - t.loc[winner, 'cost_m']:,.1f}M budget remaining"
        )

        c4.metric(
            "Net contribution",
            f"{t.loc[winner, 'net_contribution_m']:,.1f}M VND"
        )

    else:

        st.warning(
            "No strategy satisfies all six decision criteria."
        )

    st.divider()

    # --------------------------------------------------------
    # Business assumptions
    # --------------------------------------------------------

    with st.expander("Business assumptions from the notebook"):

        assumptions = pd.DataFrame({
            "Assumption": [
                "Campaign duration",
                "Pilot households",
                "Target households",
                "Average spending per group",
                "Contribution margin",
                "Campaign budget",
                "Car parking capacity",
                "Motorbike parking capacity",
                "Maximum parking occupancy",
                "Average dwell time",
                "Daily operating hours",
                "Parking peak factor"
            ],
            "Value": [
                f"{weeks} weeks",
                f"{n_households:,}",
                f"{n_households * multiplier:,}",
                f"{spend_per_group:,} VND",
                f"{margin:.0%}",
                f"{budget_m} million VND",
                f"{car_capacity:,} bays",
                f"{bike_capacity:,} bays",
                f"{parking_limit:.0%}",
                "1.5 hours",
                "12 hours",
                "2"
            ]
        })

        st.dataframe(
            assumptions,
            hide_index=True,
            use_container_width=True
        )

    # --------------------------------------------------------
    # KPI target visualization
    # --------------------------------------------------------

    st.subheader("Strategic target map")

    target_map = (
        t.reset_index()
        .rename(columns={"index": "Strategy"})
    )

    fig = px.scatter(
        target_map,
        x="footfall_growth_pct",
        y="car_delta_pp",
        color="Strategy",
        color_discrete_map=COLORS,
        text="Strategy",
        hover_data=[
            "cost_m",
            "net_contribution_m",
            "qualifies"
        ],
        title="Footfall growth versus car-arrival share increase",
        labels={
            "footfall_growth_pct": "Mon–Thu footfall growth (%)",
            "car_delta_pp": "Car-arrival share change (pp)",
            "cost_m": "Campaign cost (million VND)",
            "net_contribution_m": "Net contribution (million VND)"
        }
    )

    fig.update_traces(
        marker=dict(size=18),
        textposition="top center"
    )

    fig.add_vline(
        x=footfall_target,
        line_dash="dash",
        line_color="#D97706",
        annotation_text="Footfall target: 10%"
    )

    fig.add_hline(
        y=car_share_target,
        line_dash="dash",
        line_color="#D97706",
        annotation_text="Car share target: +0.25 pp"
    )

    fig.add_annotation(
        xref="paper",
        yref="paper",
        x=0.98,
        y=0.98,
        text="Both KPI targets satisfied",
        showarrow=False,
        font=dict(color="#0D9488"),
        xanchor="right"
    )

    show_chart(fig, height=480)

    st.caption(
        "Strategies in the upper-right region satisfy "
        "both business KPI targets. They must also pass "
        "the financial and operational constraints."
    )

    # --------------------------------------------------------
    # Six decision criteria
    # --------------------------------------------------------

    st.subheader("Decision criteria scorecard")

    criteria_labels = {
        "Footfall": "Footfall growth ≥ 10%",
        "Car share": "Car share increase ≥ 0.25 pp",
        "Budget": "Campaign cost ≤ 300M VND",
        "Contribution": "Positive net contribution",
        "Motorbike visitors": "No decline in motorbike visitors",
        "Parking": "Parking occupancy ≤ 90%"
    }

    decision_matrix = (
        checks.loc[["A", "B", "C"]]
        .T
        .rename(index=criteria_labels)
    )

    decision_matrix.loc["Overall qualification"] = (
        t.loc[["A", "B", "C"], "qualifies"]
    )

    decision_display = decision_matrix.replace({
        True: "PASS",
        False: "FAIL"
    })

    def highlight_decision(value):

        if value == "PASS":
            return (
                "color: #059669; "
                "font-weight: bold;"
            )

        return (
            "color: #DC2626; "
            "font-weight: bold;"
        )

    styled = decision_display.style.applymap(
        highlight_decision
    )

    st.dataframe(
        styled,
        use_container_width=True
    )

    st.divider()

    # --------------------------------------------------------
    # Financial results
    # --------------------------------------------------------

    st.subheader("Financial performance")

    col1, col2 = st.columns(2)

    with col1:

        strategy_bar(
            t["cost_m"],
            "Campaign cost",
            "Million VND",
            target=budget_m,
            target_label="Budget: 300M VND"
        )

    with col2:

        strategy_bar(
            t["net_contribution_m"],
            "Incremental tenant contribution",
            "Million VND",
            target=0,
            target_label="Break-even"
        )

    st.latex(
        r"\text{Net contribution}="
        r"\Delta\text{Group visits}"
        r"\times\text{Spending}"
        r"\times\text{Margin}"
        r"-\text{Campaign cost}"
    )

    st.caption(
        "Incremental tenant contribution is not "
        "AEON corporate profit."
    )

    st.divider()

    # --------------------------------------------------------
    # Operational constraints
    # --------------------------------------------------------

    st.subheader("Operational performance")

    col1, col2 = st.columns(2)

    with col1:

        strategy_bar(
            t["bike_growth_pct"],
            "Motorbike visitor growth",
            "Growth (%)",
            target=0,
            target_label="No decline"
        )

    with col2:

        parking = pd.DataFrame({
            "Private car": t["car_parking_pct"],
            "Motorbike": t["bike_parking_pct"]
        })

        parking_long = (
            parking.rename_axis("Strategy")
            .reset_index()
            .melt(
                id_vars="Strategy",
                var_name="Parking type",
                value_name="Occupancy"
            )
        )

        fig = px.bar(
            parking_long,
            x="Strategy",
            y="Occupancy",
            color="Parking type",
            barmode="group",
            title="Peak parking occupancy",
            color_discrete_map={
                "Private car": "#A52978",
                "Motorbike": "#0D9488"
            },
            labels={
                "Occupancy": "Parking occupancy (%)"
            }
        )

        fig.add_hline(
            y=90,
            line_dash="dash",
            line_color="#D97706",
            annotation_text="Maximum: 90%"
        )

        show_chart(fig)

    st.divider()

    # --------------------------------------------------------
    # Final results table
    # --------------------------------------------------------

    st.subheader("Final strategy comparison")

    summary = t[[
        "weekday_visitors",
        "footfall_growth_pct",
        "car_share_pct",
        "car_delta_pp",
        "cost_m",
        "net_contribution_m",
        "qualifies"
    ]].copy()

    summary.columns = [
        "Mon–Thu footfall",
        "Footfall growth (%)",
        "Car share (%)",
        "Car change (pp)",
        "Cost (million VND)",
        "Net contribution (million VND)",
        "Qualifies"
    ]

    st.dataframe(
        summary.round(2),
        use_container_width=True
    )

    # --------------------------------------------------------
    # Final recommendation explanation
    # --------------------------------------------------------

    st.subheader("Management recommendation")

    for strategy in ["A", "B", "C"]:

        failed = checks.columns[
            ~checks.loc[strategy]
        ].tolist()

        if strategy == winner:

            st.success(
                f"Strategy {strategy}: RECOMMENDED — "
                f"{OFFERS[strategy]}. "
                "Meets all decision criteria."
            )

        elif len(failed) == 0:

            st.info(
                f"Strategy {strategy}: FEASIBLE — "
                "Meets all criteria but generates lower "
                "net contribution than the recommended strategy."
            )

        else:

            failed_text = ", ".join(failed)

            st.error(
                f"Strategy {strategy}: NOT QUALIFIED — "
                f"Failed criteria: {failed_text}."
            )

    # --------------------------------------------------------
    # Download results
    # --------------------------------------------------------

    st.download_button(
        label="Download final strategy results (CSV)",
        data=summary.to_csv().encode("utf-8"),
        file_name="aeon_strategy_results.csv",
        mime="text/csv"
    )

    with st.expander("Discussion and limitations"):

        st.markdown("""
        ### Discussion questions

        1. Why might the strategy with the highest visit rate
           not be the recommended strategy?

        2. Why might the most profitable strategy fail
           to meet AEON's overall business objectives?

        3. Why do we use visitor-people for footfall but
           group visits for spending?

        4. What additional information should AEON collect
           before implementing the selected strategy?

        ### Limitations

        - The rollout assumes stable weekly customer responses.
        - No spillovers or displacement across days or weeks.
        - Financial and parking assumptions are illustrative.
        - The multinomial logit model assumes IIA.
        - Standard errors do not account for repeated
          observations within households.
        - All customer data and business assumptions are fictional.
        """)


# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    "AEON Mall Binh Duong Canary | MBA 520 | "
    "Customer Choice Modeling and Marketing Strategy Analysis"
)

st.caption(
    "Source: MBA_520_Week3_1.ipynb and "
    "aeon_customers_experiment.csv. "
    "Educational simulation using fictional customer data."
)
