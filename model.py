# 1. Import libraries
import pickle
import random
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.metrics import accuracy_score, confusion_matrix

FEATURES = ["attendance", "internal", "assignment", "hours", "previous"]

# 2. Create dataset (synthetic)
random.seed(42)
data = []
for _ in range(2000):
    att, internal = random.uniform(30, 100), random.uniform(10, 100)
    done, hours = random.randint(0, 1), random.uniform(0, 10)
    prev = random.uniform(20, 100)
    score = .25*att + .30*internal + .25*prev + min(hours, 6)*2 + done*8
    label = "Fail" if score < 50 or att < 40 else "Needs Improvement" if score < 65 else "Pass"
    data.append([att, internal, done, hours, prev, label])

# 3. Separate features and target
X = [row[:-1] for row in data]
y = [row[-1] for row in data]

# 4. Split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y)

# 5-6. Apply and train the Decision Tree
model = DecisionTreeClassifier(max_depth=7, random_state=42)
model.fit(X_train, y_train)

# 7-9. Test, accuracy, confusion matrix
pred = model.predict(X_test)
print(f"Accuracy: {accuracy_score(y_test, pred):.2%}")
print("Classes:", list(model.classes_))
print(confusion_matrix(y_test, pred, labels=model.classes_))

# 10. Display the tree (top levels)
print(export_text(model, feature_names=FEATURES, max_depth=3))

# 11. Save
with open("model.pkl", "wb") as f:
    pickle.dump(model, f)
print("Saved model.pkl")