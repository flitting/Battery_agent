from vector_db import rag_search

docs = rag_search(
    "battery cell structure overview cathode anode separator electrolyte current collector packaging literature",
    k=4,
)

for doc in docs:
    print(doc)