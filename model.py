import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "transaction_model.pkl")

def train_model(data):
    """
    Trains a TF-IDF + Logistic Regression model on the provided data.
    data: list of tuples (description, category)
    """
    X = [item[0] for item in data]
    y = [item[1] for item in data]
    
    pipeline = Pipeline([
        ('tfidf', TfidfVectorizer(ngram_range=(1, 2), stop_words='english')),
        ('clf', LogisticRegression(max_iter=1000))
    ])
    
    pipeline.fit(X, y)
    joblib.dump(pipeline, MODEL_PATH)
    return pipeline

def load_model():
    if os.path.exists(MODEL_PATH):
        return joblib.load(MODEL_PATH)
    return None

def predict(description, model=None):
    if model is None:
        model = load_model()
    
    if model is None:
        return {"category": "Others", "confidence": 0.0}
    
    category = model.predict([description])[0]
    probabilities = model.predict_proba([description])[0]
    confidence = max(probabilities)
    
    return {
        "category": category,
        "confidence": float(confidence)
    }
