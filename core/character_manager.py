import json
import os
from typing import List, Dict, Optional
import sqlite3
from datetime import datetime

class CharacterManager:
    def __init__(self, db_path="characters.db"):
        self.db_path = db_path
        self._init_database()
    
    def _init_database(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS characters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                description TEXT,
                voice_style TEXT,
                gender TEXT,
                created_at TIMESTAMP,
                usage_count INTEGER DEFAULT 0
            )
        """)
        
        conn.commit()
        conn.close()
    
    def add_character(self, character: Dict) -> int:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute("""
                INSERT INTO characters (name, description, voice_style, gender, created_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                character['name'],
                character['description'],
                character['voice_style'],
                character['gender'],
                datetime.now()
            ))
            
            conn.commit()
            character_id = cursor.lastrowid
            return character_id
        except sqlite3.IntegrityError:
            return -1  # Character already exists
        finally:
            conn.close()
    
    def get_character(self, name: str) -> Optional[Dict]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM characters WHERE name = ?
        """, (name,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                'id': row[0],
                'name': row[1],
                'description': row[2],
                'voice_style': row[3],
                'gender': row[4],
                'created_at': row[5],
                'usage_count': row[6]
            }
        return None
    
    def get_all_characters(self) -> List[Dict]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM characters ORDER BY usage_count DESC")
        rows = cursor.fetchall()
        conn.close()
        
        characters = []
        for row in rows:
            characters.append({
                'id': row[0],
                'name': row[1],
                'description': row[2],
                'voice_style': row[3],
                'gender': row[4],
                'created_at': row[5],
                'usage_count': row[6]
            })
        
        return characters
    
    def update_usage(self, name: str):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE characters 
            SET usage_count = usage_count + 1 
            WHERE name = ?
        """, (name,))
        
        conn.commit()
        conn.close()