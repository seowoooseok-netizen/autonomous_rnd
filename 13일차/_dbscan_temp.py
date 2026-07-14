import os
import numpy as np
import pandas as pd
from sklearn.impute import KNNImputer
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors
from sklearn.cluster import DBSCAN

BASE = os.path.dirname(os.path.abspath(__file__))
data = pd.read_csv(os.path.join(BASE, 'dataset', 'day6_vibecoding.csv'))

for col in ['InternetService', 'PaymentMethod']:
    data[col] = data[col].fillna(data[col].mode()[0])
data['TotalCharges'] = data['TotalCharges'].fillna(data['TotalCharges'].median())
data[['tenure', 'MonthlyCharges']] = KNNImputer(n_neighbors=5).fit_transform(data[['tenure', 'MonthlyCharges']])

X = data.drop(columns=['Churn'])
X[['tenure', 'MonthlyCharges', 'TotalCharges']] = StandardScaler().fit_transform(X[['tenure', 'MonthlyCharges', 'TotalCharges']])
for col, mapping in {
    'gender': {'Male': 1, 'Female': 0},
    'Partner': {'Yes': 1, 'No': 0},
    'Dependents': {'Yes': 1, 'No': 0},
    'PhoneService': {'Yes': 1, 'No': 0},
    'PaperlessBilling': {'Yes': 1, 'No': 0},
}.items():
    X[col] = X[col].map(mapping)
X = pd.get_dummies(X, columns=[
    'MultipleLines', 'InternetService', 'OnlineSecurity', 'OnlineBackup',
    'DeviceProtection', 'TechSupport', 'StreamingTV', 'StreamingMovies',
    'Contract', 'PaymentMethod'
], drop_first=True)

min_samples = X.shape[1] + 1
neighbors = NearestNeighbors(n_neighbors=min_samples)
distances = neighbors.fit(X).kneighbors(X)[0]
k_distances = np.sort(distances[:, min_samples - 1])

print('shape:', X.shape)
print('min_samples:', min_samples)
for p in [85, 90, 92, 95, 97, 99]:
    idx = int(len(k_distances) * p / 100)
    print(f'percentile {p}: eps ~ {k_distances[idx]:.3f}')

print('\neps candidates:')
for eps in [2.0, 2.3, 2.5, 2.7, 3.0, 3.5]:
    labels = DBSCAN(eps=eps, min_samples=min_samples).fit_predict(X)
    n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    n_noise = (labels == -1).sum()
    print(f'eps={eps}: clusters={n_clusters}, noise={n_noise}')
