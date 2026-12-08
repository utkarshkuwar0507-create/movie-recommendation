import streamlit as st

from config import ROOT

from src.dashboard import configure

configure("About Project")
st.title("About Project")
st.markdown("""
### Objective

Use explicit movie ratings to identify shared tastes and recommend titles a
user has yet to rate. Compare personalization methods against a catalog-wide
baseline.

### Methodology

1. **Prepare the data.** Validate IDs and star ratings, keep the latest rating
   per user–movie pair, and pivot into a user–movie rating matrix with
   missing entries.
2. **Group users.** Subtract each user's mean from their observed ratings, fill
   missing deviations with zero, and normalize to unit length. Compare K-Means
   models for 2–8 clusters with silhouette and inertia. PCA shows a 2D view.
3. **Recommend movies.** Use positive cosine similarity to weight up to 40
   neighbors, combine those estimates with cluster ratings, and rank unseen
   titles. Regularized catalog averages stabilize scores with limited evidence.
4. **Evaluate.** Fit on the official training partition and compare popularity,
   collaborative, cluster, and hybrid approaches on the official test partition.

### Technologies

Python, Pandas, NumPy, scikit-learn, Streamlit, and Plotly. The included
report script also exports charts through Matplotlib and Seaborn.

### Future work

Evaluate the preference-based onboarding flow, test recommendation diversity
and catalog coverage, and validate on more recent interaction data.

[MovieLens 100K · GroupLens](https://grouplens.org/datasets/movielens/100k/)
""")

st.subheader("Data and image credits")
st.image(str(ROOT / "assets" / "tmdb-logo.svg"), width=96)
st.write("This product uses the TMDB API but is not endorsed or certified by TMDB.")





with st.expander("Research and catalog tools"):
    for page, label in (
        ("pages/1_Dataset_Explorer.py", "Dataset Explorer"),
        ("pages/2_User_Clustering.py", "User Clustering"),
        ("pages/3_Movie_Recommendations.py", "MovieLens Recommendations"),
        ("pages/4_Model_Evaluation.py", "Model Evaluation"),
        ("pages/9_Global_Movie_Database.py", "Catalog Management"),
    ):
        st.page_link(page, label=label)

