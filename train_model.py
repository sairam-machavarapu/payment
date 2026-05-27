from train_data import TRAINING_DATA
from model import train_model
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score

def run_training():
    print("Starting model training...")
    
    # Split data for evaluation
    descriptions = [d[0] for d in TRAINING_DATA]
    categories = [d[1] for d in TRAINING_DATA]
    
    X_train, X_test, y_train, y_test = train_test_split(
        descriptions, categories, test_size=0.2, random_state=42
    )
    
    # Combine back for training function
    train_set = list(zip(X_train, y_train))
    
    model = train_model(train_set)
    
    # Test accuracy
    predictions = model.predict(X_test)
    accuracy = accuracy_score(y_test, predictions)
    
    print(f"Model trained successfully!")
    print(f"Test Accuracy: {accuracy * 100:.2f}%")
    print("Model saved to transaction_model.pkl")

if __name__ == "__main__":
    run_training()
