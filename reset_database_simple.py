#!/usr/bin/env python
"""
Simple database reset script - keeps only vacancies
Run from AURUM_HR_BACKEND directory: python reset_database_simple.py
"""

import os
import sys
import sqlite3
import shutil
from datetime import datetime

def reset_database():
    """Reset database to keep only vacancy data"""
    
    db_file = "db.sqlite3"
    backup_file = f"db_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sqlite3"
    
    print("=" * 60)
    print("DATABASE RESET - KEEP ONLY VACANCY DATA")
    print("=" * 60)
    
    # Check if database exists
    if not os.path.exists(db_file):
        print(f"❌ Database file '{db_file}' not found!")
        print("   Make sure you're running this from the AURUM_HR_BACKEND directory")
        return
    
    # Create backup
    print(f"📦 Creating backup: {backup_file}")
    shutil.copy2(db_file, backup_file)
    
    # Connect to database
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    
    # Get counts before reset
    print("\n📊 CURRENT DATABASE:")
    tables = [
        ('accounts_user', 'Users'),
        ('applications_application', 'Applications'),
        ('accounts_candidateprofile', 'Candidate Profiles'),
        ('accounts_clinicprofile', 'Clinic Profiles'),
        ('clinics_vacancy', 'Vacancies')
    ]
    
    counts = {}
    for table, name in tables:
        try:
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            count = cursor.fetchone()[0]
            counts[table] = count
            print(f"   {name}: {count}")
        except:
            print(f"   {name}: Table not found")
    
    # Get superuser count
    try:
        cursor.execute("SELECT COUNT(*) FROM accounts_user WHERE is_superuser = 1")
        superuser_count = cursor.fetchone()[0]
        print(f"   Superusers: {superuser_count}")
    except:
        superuser_count = 0
    
    print(f"\n💾 Total records: {sum(counts.values())}")
    
    confirmation = input("\n⚠️  RESET DATABASE? This will delete ALL data except vacancies. (yes/NO): ")
    
    if confirmation.lower() != 'yes':
        print("❌ Operation cancelled.")
        conn.close()
        return
    
    print("\n🔄 Resetting database...")
    
    try:
        # Start transaction
        cursor.execute("BEGIN TRANSACTION")
        
        # Step 1: Delete all applications
        print("1. Deleting applications...")
        try:
            cursor.execute("DELETE FROM applications_application")
            print(f"   ✓ Deleted {cursor.rowcount} applications")
        except:
            print("   ⚠️ Applications table not found or error")
        
        # Step 2: Delete all candidate profiles
        print("2. Deleting candidate profiles...")
        try:
            cursor.execute("DELETE FROM accounts_candidateprofile")
            print(f"   ✓ Deleted {cursor.rowcount} candidate profiles")
        except:
            print("   ⚠️ Candidate profiles table not found or error")
        
        # Step 3: Keep only users linked to clinics with vacancies
        print("3. Cleaning users...")
        try:
            # Get users linked to clinics with vacancies
            cursor.execute("""
                SELECT DISTINCT cp.user_id 
                FROM accounts_clinicprofile cp
                JOIN clinics_vacancy v ON cp.id = v.clinic_id
            """)
            clinic_users = [row[0] for row in cursor.fetchall()]
            
            # Delete other non-superuser users
            if clinic_users:
                placeholders = ','.join(['?'] * len(clinic_users))
                cursor.execute(f"""
                    DELETE FROM accounts_user 
                    WHERE is_superuser = 0 
                    AND id NOT IN ({placeholders})
                """, clinic_users)
            else:
                cursor.execute("DELETE FROM accounts_user WHERE is_superuser = 0")
            
            print(f"   ✓ Deleted {cursor.rowcount} regular users")
            print(f"   ✓ Kept {len(clinic_users)} clinic users with vacancies")
        except Exception as e:
            print(f"   ⚠️ Error cleaning users: {e}")
        
        # Step 4: Delete clinic profiles without vacancies
        print("4. Cleaning clinic profiles...")
        try:
            cursor.execute("""
                DELETE FROM accounts_clinicprofile 
                WHERE id NOT IN (
                    SELECT DISTINCT clinic_id 
                    FROM clinics_vacancy
                )
            """)
            print(f"   ✓ Deleted {cursor.rowcount} clinic profiles without vacancies")
        except:
            print("   ⚠️ Error cleaning clinic profiles")
        
        # Step 5: Reset auto-increment counters (optional but clean)
        print("5. Resetting counters...")
        try:
            cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('applications_application', 'accounts_candidateprofile')")
            print("   ✓ Reset auto-increment counters")
        except:
            print("   ⚠️ Could not reset counters")
        
        # Commit transaction
        conn.commit()
        
        # Get final counts
        print("\n📊 FINAL DATABASE:")
        final_counts = {}
        for table, name in tables:
            try:
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                count = cursor.fetchone()[0]
                final_counts[table] = count
                print(f"   {name}: {count}")
            except:
                print(f"   {name}: Table not found")
        
        print(f"\n✅ DATABASE RESET COMPLETE")
        print(f"💾 Backup saved as: {backup_file}")
        print(f"📁 Database file: {db_file}")
        
        # Show summary
        print("\n📈 SUMMARY:")
        print(f"   Vacancies preserved: {final_counts.get('clinics_vacancy', 0)}")
        print(f"   Clinic profiles kept: {final_counts.get('accounts_clinicprofile', 0)}")
        print(f"   Users kept: {final_counts.get('accounts_user', 0)}")
        print(f"   Applications removed: {counts.get('applications_application', 0)}")
        print(f"   Candidate profiles removed: {counts.get('accounts_candidateprofile', 0)}")
        
    except Exception as e:
        # Rollback on error
        conn.rollback()
        print(f"\n❌ Error during reset: {str(e)}")
        print("Transaction rolled back.")
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    # Change to script directory
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    reset_database()