"""
Django management command to delete all database data except vacancy data.
Usage: python manage.py cleanup_database [--quick] [--dry-run]
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from authentication.models import User
from applications.models import Application
from candidates.models import CandidateProfile
from clinics.models import ClinicProfile
from clinics.vacancies.models import Vacancy

class Command(BaseCommand):
    help = 'Delete all database data except vacancy data and superusers'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--quick',
            action='store_true',
            help='Quick cleanup: delete only applications and candidates'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be deleted without actually deleting'
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Skip confirmation prompt'
        )
    
    def handle(self, *args, **options):
        quick_mode = options['quick']
        dry_run = options['dry_run']
        force = options['force']
        
        if quick_mode:
            self.quick_cleanup(dry_run, force)
        else:
            self.full_cleanup(dry_run, force)
    
    def full_cleanup(self, dry_run=False, force=False):
        """Delete all data except vacancies and superusers"""
        
        self.stdout.write(self.style.WARNING("=" * 60))
        self.stdout.write(self.style.WARNING("DATABASE CLEANUP - DELETE ALL DATA EXCEPT VACANCIES"))
        self.stdout.write(self.style.WARNING("=" * 60))
        
        # Get counts before deletion
        total_users = User.objects.count()
        total_applications = Application.objects.count()
        total_candidates = CandidateProfile.objects.count()
        total_clinics = ClinicProfile.objects.count()
        total_vacancies = Vacancy.objects.count()
        superusers = User.objects.filter(is_superuser=True).count()
        
        self.stdout.write(f"\n📊 CURRENT DATABASE STATS:")
        self.stdout.write(f"   Users: {total_users} (including {superusers} superusers)")
        self.stdout.write(f"   Applications: {total_applications}")
        self.stdout.write(f"   Candidate Profiles: {total_candidates}")
        self.stdout.write(f"   Clinic Profiles: {total_clinics}")
        self.stdout.write(f"   Vacancies: {total_vacancies}")
        
        if dry_run:
            self.stdout.write(self.style.WARNING("\n🔍 DRY RUN - No changes will be made"))
        
        if not force and not dry_run:
            confirmation = input("\n⚠️  WARNING: This will delete ALL data except vacancies and superusers. Continue? (yes/NO): ")
            if confirmation.lower() != 'yes':
                self.stdout.write(self.style.ERROR("❌ Operation cancelled."))
                return
        
        self.stdout.write("\n🔄 Starting database cleanup...")
        
        try:
            if dry_run:
                # Dry run - just show what would be deleted
                self.stdout.write("1. Would delete all applications...")
                self.stdout.write(f"   📊 {total_applications} applications would be deleted")
                
                self.stdout.write("2. Would delete all candidate profiles...")
                self.stdout.write(f"   📊 {total_candidates} candidate profiles would be deleted")
                
                # Find users to keep
                clinics_with_vacancies = ClinicProfile.objects.filter(vacancies__isnull=False).distinct()
                users_to_keep = [clinic.user_id for clinic in clinics_with_vacancies]
                regular_users = User.objects.filter(is_superuser=False)
                users_to_delete = regular_users.exclude(id__in=users_to_keep)
                
                self.stdout.write("3. Would delete non-superuser users...")
                self.stdout.write(f"   📊 {users_to_delete.count()} regular users would be deleted")
                self.stdout.write(f"   📊 {len(users_to_keep)} users linked to clinics with vacancies would be kept")
                
                self.stdout.write("4. Would delete clinic profiles without vacancies...")
                clinics_without_vacancies = ClinicProfile.objects.filter(vacancies__isnull=True)
                self.stdout.write(f"   📊 {clinics_without_vacancies.count()} clinic profiles without vacancies would be deleted")
                
                self.stdout.write("5. Would clean up orphaned data...")
                users_without_profile = User.objects.filter(
                    is_superuser=False,
                    clinic_profile__isnull=True,
                    candidate_profile__isnull=True
                )
                self.stdout.write(f"   📊 {users_without_profile.count()} orphaned users would be deleted")
                
            else:
                # Actual deletion
                with transaction.atomic():
                    # Step 1: Delete all applications
                    self.stdout.write("1. Deleting applications...")
                    deleted_apps, _ = Application.objects.all().delete()
                    self.stdout.write(self.style.SUCCESS(f"   ✓ Deleted {deleted_apps} applications"))
                    
                    # Step 2: Delete all candidate profiles
                    self.stdout.write("2. Deleting candidate profiles...")
                    deleted_candidates, _ = CandidateProfile.objects.all().delete()
                    self.stdout.write(self.style.SUCCESS(f"   ✓ Deleted {deleted_candidates} candidate profiles"))
                    
                    # Step 3: Delete non-superuser users
                    self.stdout.write("3. Deleting non-superuser users...")
                    
                    regular_users = User.objects.filter(is_superuser=False)
                    regular_user_count = regular_users.count()
                    
                    clinics_with_vacancies = ClinicProfile.objects.filter(vacancies__isnull=False).distinct()
                    users_to_keep = [clinic.user_id for clinic in clinics_with_vacancies]
                    
                    users_to_delete = regular_users.exclude(id__in=users_to_keep)
                    deleted_users_count = users_to_delete.count()
                    users_to_delete.delete()
                    
                    self.stdout.write(self.style.SUCCESS(f"   ✓ Deleted {deleted_users_count} regular users"))
                    self.stdout.write(f"   📊 Kept {regular_user_count - deleted_users_count} users linked to clinics with vacancies")
                    
                    # Step 4: Delete clinic profiles without vacancies
                    self.stdout.write("4. Deleting clinic profiles without vacancies...")
                    clinics_without_vacancies = ClinicProfile.objects.filter(vacancies__isnull=True)
                    deleted_clinics_count = clinics_without_vacancies.count()
                    clinics_without_vacancies.delete()
                    self.stdout.write(self.style.SUCCESS(f"   ✓ Deleted {deleted_clinics_count} clinic profiles without vacancies"))
                    
                    # Step 5: Clean up orphaned data
                    self.stdout.write("5. Cleaning up orphaned data...")
                    
                    users_without_profile = User.objects.filter(
                        is_superuser=False,
                        clinic_profile__isnull=True,
                        candidate_profile__isnull=True
                    )
                    orphaned_users = users_without_profile.count()
                    users_without_profile.delete()
                    self.stdout.write(self.style.SUCCESS(f"   ✓ Deleted {orphaned_users} orphaned users"))
                    
                    # Get final counts
                    final_users = User.objects.count()
                    final_applications = Application.objects.count()
                    final_candidates = CandidateProfile.objects.count()
                    final_clinics = ClinicProfile.objects.count()
                    final_vacancies = Vacancy.objects.count()
            
            if not dry_run:
                self.stdout.write(self.style.SUCCESS("\n" + "=" * 60))
                self.stdout.write(self.style.SUCCESS("✅ DATABASE CLEANUP COMPLETE"))
                self.stdout.write(self.style.SUCCESS("=" * 60))
                
                self.stdout.write(f"\n📊 FINAL DATABASE STATS:")
                self.stdout.write(f"   Users: {final_users} (preserved: superusers + clinic users with vacancies)")
                self.stdout.write(f"   Applications: {final_applications}")
                self.stdout.write(f"   Candidate Profiles: {final_candidates}")
                self.stdout.write(f"   Clinic Profiles: {final_clinics}")
                self.stdout.write(f"   Vacancies: {final_vacancies}")
                
                self.stdout.write(f"\n🗑️  DELETED:")
                self.stdout.write(f"   Applications: {total_applications}")
                self.stdout.write(f"   Candidate Profiles: {total_candidates}")
                self.stdout.write(f"   Regular Users: {deleted_users_count}")
                self.stdout.write(f"   Clinic Profiles without vacancies: {deleted_clinics_count}")
                self.stdout.write(f"   Orphaned Users: {orphaned_users}")
                
                self.stdout.write(f"\n💾 PRESERVED:")
                self.stdout.write(f"   Superusers: {superusers}")
                self.stdout.write(f"   Vacancies: {final_vacancies}")
                self.stdout.write(f"   Clinic Profiles with vacancies: {final_clinics}")
                self.stdout.write(f"   Users linked to those clinics: {final_users - superusers}")
                
                self.stdout.write(self.style.SUCCESS("\n✅ Database cleanup successful!"))
            else:
                self.stdout.write(self.style.WARNING("\n🔍 Dry run complete - no changes were made"))
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"\n❌ Error during cleanup: {str(e)}"))
            if not dry_run:
                self.stdout.write(self.style.ERROR("Transaction rolled back."))
            raise
    
    def quick_cleanup(self, dry_run=False, force=False):
        """Quick cleanup - just delete applications and candidate profiles"""
        
        self.stdout.write(self.style.WARNING("\n⚡ QUICK CLEANUP - Applications and Candidates only"))
        self.stdout.write(self.style.WARNING("=" * 60))
        
        total_applications = Application.objects.count()
        total_candidates = CandidateProfile.objects.count()
        
        self.stdout.write(f"\n📊 CURRENT STATS:")
        self.stdout.write(f"   Applications: {total_applications}")
        self.stdout.write(f"   Candidate Profiles: {total_candidates}")
        
        if dry_run:
            self.stdout.write(self.style.WARNING("\n🔍 DRY RUN - No changes will be made"))
        
        if not force and not dry_run:
            confirmation = input("\n⚠️  Delete all applications and candidate profiles? (yes/NO): ")
            if confirmation.lower() != 'yes':
                self.stdout.write(self.style.ERROR("❌ Operation cancelled."))
                return
        
        self.stdout.write("\n🔄 Starting quick cleanup...")
        
        try:
            if dry_run:
                self.stdout.write("1. Would delete all applications...")
                self.stdout.write(f"   📊 {total_applications} applications would be deleted")
                
                self.stdout.write("2. Would delete all candidate profiles...")
                self.stdout.write(f"   📊 {total_candidates} candidate profiles would be deleted")
            else:
                with transaction.atomic():
                    # Delete applications
                    self.stdout.write("1. Deleting applications...")
                    deleted_apps, _ = Application.objects.all().delete()
                    self.stdout.write(self.style.SUCCESS(f"   ✓ Deleted {deleted_apps} applications"))
                    
                    # Delete candidate profiles
                    self.stdout.write("2. Deleting candidate profiles...")
                    deleted_candidates, _ = CandidateProfile.objects.all().delete()
                    self.stdout.write(self.style.SUCCESS(f"   ✓ Deleted {deleted_candidates} candidate profiles"))
                    
                    self.stdout.write(self.style.SUCCESS("\n✅ Quick cleanup complete!"))
            
            if dry_run:
                self.stdout.write(self.style.WARNING("\n🔍 Dry run complete - no changes were made"))
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"\n❌ Error during cleanup: {str(e)}"))
            if not dry_run:
                self.stdout.write(self.style.ERROR("Transaction rolled back."))
            raise