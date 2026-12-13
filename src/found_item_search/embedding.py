import os
import time

import numpy as np
import psycopg
from dotenv import load_dotenv
from google import genai
from google.genai import types
from numpy.linalg import norm
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")
BATCH_SIZE = 100


def embed(texts: list[str]) -> list[list[float]]:
    client = genai.Client(api_key=API_KEY)
    contents: list[types.Content] = [
        types.Content(parts=[types.Part(text=text)]) for text in texts
    ]

    result = client.models.embed_content(
        model="gemini-embedding-2",
        contents=contents,
        config=types.EmbedContentConfig(output_dimensionality=768),
    )

    result_embeddings = result.embeddings
    if result_embeddings is None or len(result_embeddings) != len(texts):
        raise RuntimeError("Not every text has an embedding")

    embedding_values = []
    for embedding in result_embeddings:
        if embedding is None or embedding.values is None:
            raise RuntimeError("Embedding is empty")
        embedding_values.append(embedding.values)
    return embedding_values


def get_cosine_similarity(a: list[float], b: list[float]) -> float:
    cosine_similarity = np.dot(a=a, b=b) / (norm(a) * norm(b))
    return float(cosine_similarity)


while True:
    with psycopg.connect() as conn:
        register_vector(conn)
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """SELECT report_id, bag_description 
                    FROM bag_reports WHERE embedding IS NULL 
                    AND 
                    bag_description IS NOT NULL 
                    ORDER BY report_id
                    LIMIT %s
                """,
                (BATCH_SIZE,),
            )

            bag_descriptions = cur.fetchall()

            if not bag_descriptions:
                break

            text_to_embed = []
            embeddings = []

            for i in range(len(bag_descriptions)):
                text_to_embed.append(bag_descriptions[i]["bag_description"])
                embeddings.append(
                    {"report_id": bag_descriptions[i]["report_id"], "embedded_desc": ""}
                )

            result = embed(texts=text_to_embed)

            for i in range(len(result)):
                embeddings[i]["embedded_desc"] = np.array(result[i])

            cur.executemany(
                """UPDATE bag_reports
                SET embedding = %(embedded_desc)s
                WHERE report_id = %(report_id)s
                """,
                embeddings,
            )

            conn.commit()

            time.sleep(2)

if __name__ == "__main__":
    while True:
        with psycopg.connect() as conn:
            register_vector(conn)
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    """SELECT report_id, bag_description 
                        FROM bag_reports WHERE embedding IS NULL 
                        AND 
                        bag_description IS NOT NULL 
                        ORDER BY report_id
                        LIMIT %s
                    """,
                    (BATCH_SIZE,),
                )

                bag_descriptions = cur.fetchall()

                if not bag_descriptions:
                    break

                text_to_embed = []
                embeddings = []

                for i in range(len(bag_descriptions)):
                    text_to_embed.append(bag_descriptions[i]["bag_description"])
                    embeddings.append(
                        {
                            "report_id": bag_descriptions[i]["report_id"],
                            "embedded_desc": "",
                        }
                    )

                result = embed(texts=text_to_embed)

                for i in range(len(result)):
                    embeddings[i]["embedded_desc"] = np.array(result[i])

                cur.executemany(
                    """UPDATE bag_reports
                    SET embedding = %(embedded_desc)s
                    WHERE report_id = %(report_id)s
                    """,
                    embeddings,
                )

                conn.commit()

                break
