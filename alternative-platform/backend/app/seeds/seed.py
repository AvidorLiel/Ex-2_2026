import datetime
import uuid
from sqlalchemy import select
from app.core.config import settings
from app.core.security import get_password_hash
from app.db.base import Base
from app.db.session import SyncSessionLocal, sync_engine
from app.models.academic import (
    Course,
    CourseEnrollment,
    CourseStaff,
    Lesson,
    LessonStatus,
    LessonType,
    StudentTutorialGroupHistory,
    TutorialGroup,
    TutorialGroupStaff,
)
from app.models.auth import Permission, Role, RolePermission, User, UserRole


def seed_database():
    print("🌱 Starting initial synthetic database seeding (Alembic managed schema)...")
    session = SyncSessionLocal()
    try:
        # 1. Seed Roles
        roles_data = [
            ("project_owner", "מנהל פרויקט / בעל הרשאות על", "גישה מורחבת מלאה, מעבר תפקידים וניהול המערכת"),
            ("administrator", "מנהל מערכת", "ניהול משתמשים, אינטגרציות ותשתיות"),
            ("lecturer", "מרצה", "ניהול קורסים, שיעורים, נוכחות וסקרי זמן-אמת"),
            ("teaching_assistant", "מתרגל / עוזר הוראה", "ניהול קבוצות תרגול ומענה לסטודנטים"),
            ("student", "סטודנט", "רישום נוכחות, מענה לסקרים, הגשת מטלות ושאלות"),
        ]
        roles_by_name = {}
        for code, name_he, desc in roles_data:
            existing_role = session.execute(select(Role).where(Role.name == code)).scalar_one_or_none()
            if not existing_role:
                new_role = Role(name=code, display_name_he=name_he, description=desc)
                session.add(new_role)
                session.flush()
                roles_by_name[code] = new_role
            else:
                roles_by_name[code] = existing_role

        # 2. Seed Permissions
        permissions_data = [
            ("all:manage", "ניהול מלא ללא הגבלה"),
            ("attendance:read", "צפייה בנתוני נוכחות"),
            ("attendance:write", "פתיחת סבבי נוכחות ואישור"),
            ("polls:manage", "יצירה וניהול סקרים"),
            ("comments:write", "כתיבת הערות ושאלות"),
            ("comments:reply", "מענה להערות סטודנטים"),
            ("homework:review", "בדיקת מטלות ומחקרי AI"),
        ]
        for p_code, p_desc in permissions_data:
            existing_p = session.execute(select(Permission).where(Permission.code == p_code)).scalar_one_or_none()
            if not existing_p:
                session.add(Permission(code=p_code, description=p_desc))
        session.flush()

        default_hashed_pwd = get_password_hash("Demo1234!")

        # 3. Seed Designated Project Owners (Sagi Azuz & Liel Avidor)
        project_owners_data = [
            ("sagi_yos.azuz@msmail.ariel.ac.il", "שגיא עזוז (Sagi Azuz)", "315482910"),
            ("liel.avidor@msmail.ariel.ac.il", "ליאל אבידור (Liel Avidor)", "208791456"),
        ]
        for email, full_name, univ_id in project_owners_data:
            existing_user = session.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
            if not existing_user:
                po_user = User(
                    email=email.lower(),
                    full_name=full_name,
                    hashed_password=default_hashed_pwd,
                    university_id=univ_id,
                    is_active=True,
                    is_verified=True,
                    is_project_owner=True,
                )
                session.add(po_user)
                session.flush()
                # Attach project_owner role
                session.add(UserRole(user_id=po_user.id, role_id=roles_by_name["project_owner"].id))
                session.add(UserRole(user_id=po_user.id, role_id=roles_by_name["lecturer"].id))
                session.add(UserRole(user_id=po_user.id, role_id=roles_by_name["administrator"].id))

        # 4. Seed Synthetic Users for Demo & Automated Testing
        synthetic_users_data = [
            ("lecturer.demo@ariel.ac.il", "פרופ' אברהם כהן", "990001", "lecturer"),
            ("ta.demo@ariel.ac.il", "דניאל לוי (עוזר הוראה)", "990002", "teaching_assistant"),
            ("admin.demo@ariel.ac.il", "מנהל מערכת ראשי", "990003", "administrator"),
            ("student.demo@msmail.ariel.ac.il", "נועם ישראלי (סטודנט)", "880001", "student"),
            ("student2.demo@msmail.ariel.ac.il", "מאיה שפירא (סטודנטית)", "880002", "student"),
            ("student3.demo@msmail.ariel.ac.il", "איתמר גולן (סטודנט)", "880003", "student"),
        ]
        users_by_email = {}
        for email, full_name, univ_id, role_key in synthetic_users_data:
            existing_u = session.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
            if not existing_u:
                synth_user = User(
                    email=email.lower(),
                    full_name=full_name,
                    hashed_password=default_hashed_pwd,
                    university_id=univ_id,
                    is_active=True,
                    is_verified=True,
                    is_project_owner=False,
                )
                session.add(synth_user)
                session.flush()
                session.add(UserRole(user_id=synth_user.id, role_id=roles_by_name[role_key].id))
                users_by_email[email] = synth_user
            else:
                users_by_email[email] = existing_u

        # 5. Seed Demonstration Course, Groups, Staff, and Lessons
        course_code = "I2SE-2026A"
        existing_course = session.execute(select(Course).where(Course.code == course_code)).scalar_one_or_none()
        if not existing_course:
            course = Course(
                code=course_code,
                name="מבוא להנדסת תוכנה ותכנות מונחה עצמים (OOD)",
                academic_year="2026-A",
                description="קורס מרכזי ללימודי מדעי המחשב והנדסת תוכנה. כולל סקרי זמן-אמת, מעקב נוכחות חכם וסקירות AI.",
                is_active=True,
            )
            session.add(course)
            session.flush()

            # Staff
            lecturer_u = users_by_email.get("lecturer.demo@ariel.ac.il")
            ta_u = users_by_email.get("ta.demo@ariel.ac.il")
            if lecturer_u:
                session.add(CourseStaff(course_id=course.id, user_id=lecturer_u.id, role_in_course="lecturer"))

            # Tutorial Groups
            group1 = TutorialGroup(course_id=course.id, name="קבוצת תרגול 01 (יום ב' 14:00)", room="בניין 52 כיתה 201")
            group2 = TutorialGroup(course_id=course.id, name="קבוצת תרגול 02 (יום ד' 16:00)", room="בניין 52 כיתה 204")
            session.add_all([group1, group2])
            session.flush()

            if ta_u:
                session.add(TutorialGroupStaff(tutorial_group_id=group1.id, user_id=ta_u.id, role_in_group="ta"))
                session.add(TutorialGroupStaff(tutorial_group_id=group2.id, user_id=ta_u.id, role_in_group="ta"))

            # Enrollments & Historical Semantics
            now = datetime.datetime.now(datetime.timezone.utc)
            one_week_ago = now - datetime.timedelta(days=7)

            for email, target_group in [
                ("student.demo@msmail.ariel.ac.il", group1),
                ("student2.demo@msmail.ariel.ac.il", group1),
                ("student3.demo@msmail.ariel.ac.il", group2),
            ]:
                st_u = users_by_email.get(email)
                if st_u:
                    enrollment = CourseEnrollment(
                        course_id=course.id,
                        user_id=st_u.id,
                        current_tutorial_group_id=target_group.id,
                        is_active=True,
                    )
                    session.add(enrollment)
                    # History record starting 1 week ago
                    hist = StudentTutorialGroupHistory(
                        student_id=st_u.id,
                        course_id=course.id,
                        tutorial_group_id=target_group.id,
                        start_date=one_week_ago,
                        end_date=None,
                    )
                    session.add(hist)

            # Lessons
            lecture_lesson = Lesson(
                course_id=course.id,
                tutorial_group_id=None,
                lesson_type=LessonType.LECTURE,
                title="שיעור 01: ארכיטקטורת תוכנה, תבניות עיצוב ו-Vibe Coding",
                scheduled_start_time=now + datetime.timedelta(hours=2),
                scheduled_end_time=now + datetime.timedelta(hours=4),
                status=LessonStatus.SCHEDULED,
                room="אולם 1 - קמפוס אריאל",
                latitude=32.1042,
                longitude=35.2091,
                allowed_radius_meters=30.0,
                attendance_enabled=True,
                polls_enabled=True,
                comments_enabled=True,
                ai_summary_enabled=True,
            )
            tutorial_lesson = Lesson(
                course_id=course.id,
                tutorial_group_id=group1.id,
                lesson_type=LessonType.TUTORIAL,
                title="תרגול 01: עקרונות SOLID ומימוש Clean Architecture",
                scheduled_start_time=now + datetime.timedelta(days=1, hours=2),
                scheduled_end_time=now + datetime.timedelta(days=1, hours=4),
                status=LessonStatus.SCHEDULED,
                room="בניין 52 כיתה 201",
                latitude=32.1042,
                longitude=35.2091,
                allowed_radius_meters=30.0,
                attendance_enabled=True,
                polls_enabled=True,
                comments_enabled=True,
                ai_summary_enabled=True,
            )
            session.add_all([lecture_lesson, tutorial_lesson])

        session.commit()
        print("✅ Database seeding completed successfully with 100% synthetic demonstration data!")
    except Exception as e:
        session.rollback()
        print(f"❌ Error during database seeding: {e}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    seed_database()
