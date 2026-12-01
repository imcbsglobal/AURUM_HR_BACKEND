#!/usr/bin/env python
"""
Database Cleanup Script - Delete all data except vacancy data
Run with: python manage.py shell < clean_database.py
"""

import os
import sys
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'aurumhr.settings')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

django.setup()

from django.db import transaction
from authentication.models import User
from applications.models import Application
from candidates.models import CandidateProfile
from clinics.models import ClinicProfile
from clinics.vacancies.models import Vacancy

def clean_database():
    """
    Delete all database data except vacancy data.
    Preserves:
    1. Vacancy records
    2. Clinic profiles (since vacancies reference them)
    3. Superuser accounts
    """
    
    print("=" * 60)
    print("DATABASE CLEANUP - DELETE ALL DATA EXCEPT VACANCIES")
    print("=" * 60)
    
    # Get counts before deletion
    total_users = User.objects.count()
    total_applications = Application.objects.count()
    total_candidates = CandidateProfile.objects.count()
    total_clinics = ClinicProfile.objects.count()
    total_vacancies = Vacancy.objects.count()
    superusers = User.objects.filter(is_superuser=True).count()
    
    print(f"\n📊 CURRENT DATABASE STATS:")
    print(f"   Users: {total_users} (including {superusers} superusers)")
    print(f"   Applications: {total_applications}")
    print(f"   Candidate Profiles: {total_candidates}")
    print(f"   Clinic Profiles: {total_clinics}")
    print(f"   Vacancies: {total_vacancies}")
    
    confirmation = input("\n⚠️  WARNING: This will delete ALL data except vacancies and superusers. Continue? (yes/NO): ")
    
    if confirmation.lower() != 'yes':
        print("❌ Operation cancelled.")
        return
    
    print("\n🔄 Starting database cleanup...")
    
    try:
        with transaction.atomic():
            # Step 1: Delete all applications
            print("1. Deleting applications...")
            deleted_apps, _ = Application.objects.all().delete()
            print(f"   ✓ Deleted {deleted_apps} applications")
            
            # Step 2: Delete all candidate profiles
            print("2. Deleting candidate profiles...")
            deleted_candidates, _ = CandidateProfile.objects.all().delete()
            print(f"   ✓ Deleted {deleted_candidates} candidate profiles")
            
            # Step 3: Delete non-superuser users (except those linked to clinics with vacancies)
            print("3. Deleting non-superuser users...")
            
            # Get all users except superusers
            regular_users = User.objects.filter(is_superuser=False)
            regular_user_count = regular_users.count()
            
            # Find users linked to clinics that have vacancies (we need to keep these)
            clinics_with_vacancies = ClinicProfile.objects.filter(vacancies__isnull=False).distinct()
            users_to_keep = [clinic.user_id for clinic in clinics_with_vacancies]
            
            # Delete regular users not linked to clinics with vacancies
            users_to_delete = regular_users.exclude(id__in=users_to_keep)
            deleted_users_count = users_to_delete.count()
            users_to_delete.delete()
            
            print(f"   ✓ Deleted {deleted_users_count} regular users")
            print(f"   ✓ Kept {regular_user_count - deleted_users_count} users linked to clinics with vacancies")
            
            # Step 4: Delete clinic profiles without vacancies
            print("4. Deleting clinic profiles without vacancies...")
            clinics_without_vacancies = ClinicProfile.objects.filter(vacancies__isnull=True)
            deleted_clinics_count = clinics_without_vacancies.count()
            clinics_without_vacancies.delete()
            print(f"   ✓ Deleted {deleted_clinics_count} clinic profiles without vacancies")
            
            # Step 5: Clean up any orphaned data
            print("5. Cleaning up orphaned data...")
            
            # Delete users without any profile (except superusers)
            users_without_profile = User.objects.filter(
                is_superuser=False,
                clinic_profile__isnull=True,
                candidate_profile__isnull=True
            )
            orphaned_users = users_without_profile.count()
            users_without_profile.delete()
            print(f"   ✓ Deleted {orphaned_users} orphaned users")
            
            # Get final counts
            final_users = User.objects.count()
            final_applications = Application.objects.count()
            final_candidates = CandidateProfile.objects.count()
            final_clinics = ClinicProfile.objects.count()
            final_vacancies = Vacancy.objects.count()
            
            print("\n" + "=" * 60)
            print("✅ DATABASE CLEANUP COMPLETE")
            print("=" * 60)
            
            print(f"\n📊 FINAL DATABASE STATS:")
            print(f"   Users: {final_users} (preserved: superusers + clinic users with vacancies)")
            print(f"   Applications: {final_applications}")
            print(f"   Candidate Profiles: {final_candidates}")
            print(f"   Clinic Profiles: {final_clinics}")
            print(f"   Vacancies: {final_vacancies}")
            
            print(f"\n🗑️  DELETED:")
            print(f"   Applications: {total_applications}")
            print(f"   Candidate Profiles: {total_candidates}")
            print(f"   Regular Users: {deleted_users_count}")
            print(f"   Clinic Profiles without vacancies: {deleted_clinics_count}")
            print(f"   Orphaned Users: {orphaned_users}")
            
            print(f"\n💾 PRESERVED:")
            print(f"   Superusers: {superusers}")
            print(f"   Vacancies: {final_vacancies}")
            print(f"   Clinic Profiles with vacancies: {final_clinics}")
            print(f"   Users linked to those clinics: {final_users - superusers}")
            
            print("\n✅ Database cleanup successful!")
            
    except Exception as e:
        print(f"\n❌ Error during cleanup: {str(e)}")
        print("Transaction rolled back.")
        raise

def quick_clean():
    """
    Quick cleanup - just delete applications and candidate profiles
    without touching users or clinics
    """
    print("\n⚡ QUICK CLEANUP - Applications and Candidates only")
    print("=" * 60)
    
    total_applications = Application.objects.count()
    total_candidates = CandidateProfile.objects.count()
    
    print(f"\n📊 CURRENT STATS:")
    print(f"   Applications: {total_applications}")
    print(f"   Candidate Profiles: {total_candidates}")
    
    confirmation = input("\n⚠️  Delete all applications and candidate profiles? (yes/NO): ")
    
    if confirmation.lower() != 'yes':
        print("❌ Operation cancelled.")
        return
    
    print("\n🔄 Starting quick cleanup...")
    
    try:
        with transaction.atomic():
            # Delete applications
            deleted_apps, _ = Application.objects.all().delete()
            print(f"1. ✓ Deleted {deleted_apps} applications")
            
            # Delete candidate profiles
            deleted_candidates, _ = CandidateProfile.objects.all().delete()
            print(f"2. ✓ Deleted {deleted_candidates} candidate profiles")
            
            print("\n✅ Quick cleanup complete!")
            
    except Exception as e:
        print(f"\n❌ Error during cleanup: {str(e)}")
        print("Transaction rolled back.")
        raise

if __name__ == "__main__":
    print("Choose cleanup option:")
    print("1. Full cleanup (delete all except vacancies and superusers)")
    print("2. Quick cleanup (delete only applications and candidates)")
    print("3. Exit")
    
    choice = input("\nEnter choice (1/2/3): ")
    
    if choice == "1":
        clean_database()
    elif choice == "2":
        quick_clean()
    elif choice == "3":
        print("Exiting...")
    else:
        print("Invalid choice. Exiting...")