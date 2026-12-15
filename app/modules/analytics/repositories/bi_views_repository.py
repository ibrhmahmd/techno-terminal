"""
app/modules/analytics/repositories/bi_views_repository.py
──────────────────────────────────────────────────────
Plain reads of the v_bi_* views; one method per view, no business logic.
"""

from sqlalchemy import text
from sqlmodel import Session
from app.modules.analytics.schemas.bi_views_schemas import (
    BiAttendanceRateDTO,
    BiAvgRevenuePerStudentDTO,
    BiBilledVsCollectedDTO,
    BiContractInstructorCostDTO,
    BiContractInstructorsIdleDTO,
    BiCoursePerformanceDTO,
    BiCurrentWaitDurationDTO,
    BiDemographicsCompletenessDTO,
    BiEnrollmentStatusDTO,
    BiFoundingCohortStatusDTO,
    BiGenderAgeBreakdownDTO,
    BiGroupsOverCapacityDTO,
    BiHeadcountByTypeDTO,
    BiInstructorLoadDTO,
    BiKpiHeaderDTO,
    BiMonthlyRevenueDTO,
    BiNewStudentsMonthlyDTO,
    BiPaymentCompletenessDTO,
    BiPaymentMethodMixDTO,
    BiWaitingConversionStatsDTO,
    BiWaitingListByMonthDTO,
    BiWaitingListSummaryDTO,
    BiWeeklyScheduleDTO,
)


class BiViewsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_attendance_rate(self) -> list[BiAttendanceRateDTO]:
        stmt = text("""
            SELECT status,
                records,
                pct
            FROM v_bi_attendance_rate
            ORDER BY records DESC, status
        """)
        return [BiAttendanceRateDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_avg_revenue_per_student(self) -> BiAvgRevenuePerStudentDTO | None:
        stmt = text("""
            SELECT paying_students,
                total_revenue,
                avg_revenue_per_student
            FROM v_bi_avg_revenue_per_student
        """)
        row = self._session.execute(stmt).first()
        return BiAvgRevenuePerStudentDTO(**row._mapping) if row else None

    def get_billed_vs_collected(self) -> BiBilledVsCollectedDTO | None:
        stmt = text("""
            SELECT total_billed_gross,
                total_discounts,
                total_billed_net,
                enrollment_count,
                unique_students,
                total_collected,
                collection_rate_pct
            FROM v_bi_billed_vs_collected
        """)
        row = self._session.execute(stmt).first()
        return BiBilledVsCollectedDTO(**row._mapping) if row else None

    def get_contract_instructor_cost(self) -> list[BiContractInstructorCostDTO]:
        stmt = text("""
            SELECT employee_id,
                full_name,
                revenue_share_pct,
                active_groups,
                active_enrollments,
                total_level_value,
                estimated_cost
            FROM v_bi_contract_instructor_cost
            ORDER BY estimated_cost DESC, employee_id
        """)
        return [BiContractInstructorCostDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_contract_instructors_idle(self) -> list[BiContractInstructorsIdleDTO]:
        stmt = text("""
            SELECT employee_id,
                full_name,
                employment_type
            FROM v_bi_contract_instructors_idle
            ORDER BY employee_id
        """)
        return [BiContractInstructorsIdleDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_course_performance(self) -> list[BiCoursePerformanceDTO]:
        stmt = text("""
            SELECT course_id,
                course,
                category,
                price_per_level,
                groups,
                students,
                revenue,
                total_billed,
                collection_rate_pct
            FROM v_bi_course_performance
            ORDER BY revenue DESC, course_id
        """)
        return [BiCoursePerformanceDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_current_wait_duration(self) -> BiCurrentWaitDurationDTO | None:
        stmt = text("""
            SELECT avg_days_waiting,
                longest_wait_days,
                shortest_wait_days,
                median_wait_days,
                waiting_students
            FROM v_bi_current_wait_duration
        """)
        row = self._session.execute(stmt).first()
        return BiCurrentWaitDurationDTO(**row._mapping) if row else None

    def get_demographics_completeness(self) -> BiDemographicsCompletenessDTO | None:
        stmt = text("""
            SELECT missing_demographics,
                missing_gender,
                missing_dob,
                total_students,
                completeness_pct
            FROM v_bi_demographics_completeness
        """)
        row = self._session.execute(stmt).first()
        return BiDemographicsCompletenessDTO(**row._mapping) if row else None

    def get_enrollment_status(self) -> list[BiEnrollmentStatusDTO]:
        stmt = text("""
            SELECT status,
                enrollments,
                pct
            FROM v_bi_enrollment_status
            ORDER BY enrollments DESC, status
        """)
        return [BiEnrollmentStatusDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_founding_cohort_status(self) -> list[BiFoundingCohortStatusDTO]:
        stmt = text("""
            SELECT status,
                student_count
            FROM v_bi_founding_cohort_status
            ORDER BY student_count DESC, status
        """)
        return [BiFoundingCohortStatusDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_gender_age_breakdown(self) -> list[BiGenderAgeBreakdownDTO]:
        stmt = text("""
            SELECT gender,
                student_count,
                avg_age,
                min_age,
                max_age
            FROM v_bi_gender_age_breakdown
            ORDER BY gender
        """)
        return [BiGenderAgeBreakdownDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_groups_over_capacity(self) -> list[BiGroupsOverCapacityDTO]:
        stmt = text("""
            SELECT group_id,
                group_name,
                course_name,
                max_capacity,
                enrolled,
                over_by
            FROM v_bi_groups_over_capacity
            ORDER BY over_by DESC, group_id
        """)
        return [BiGroupsOverCapacityDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_headcount_by_type(self) -> list[BiHeadcountByTypeDTO]:
        stmt = text("""
            SELECT employment_type,
                headcount,
                total_monthly_salary
            FROM v_bi_headcount_by_type
            ORDER BY employment_type
        """)
        return [BiHeadcountByTypeDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_instructor_load(self) -> list[BiInstructorLoadDTO]:
        stmt = text("""
            SELECT employee_id,
                full_name,
                employment_type,
                active_groups,
                active_students
            FROM v_bi_instructor_load
            ORDER BY active_students DESC, employee_id
        """)
        return [BiInstructorLoadDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_kpi_header(self) -> BiKpiHeaderDTO | None:
        stmt = text("""
            SELECT active_students,
                waiting_students,
                new_students_this_month,
                revenue_this_month,
                revenue_all_time,
                collection_rate_pct,
                avg_revenue_per_student,
                active_groups,
                total_courses,
                groups_over_capacity,
                idle_contract_instructors,
                demographics_completeness_pct
            FROM v_bi_kpi_header
        """)
        row = self._session.execute(stmt).first()
        return BiKpiHeaderDTO(**row._mapping) if row else None

    def get_monthly_revenue(self) -> list[BiMonthlyRevenueDTO]:
        stmt = text("""
            SELECT month,
                month_date,
                num_payments,
                revenue
            FROM v_bi_monthly_revenue
            ORDER BY month_date
        """)
        return [BiMonthlyRevenueDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_new_students_monthly(self) -> list[BiNewStudentsMonthlyDTO]:
        stmt = text("""
            SELECT month,
                month_date,
                new_students
            FROM v_bi_new_students_monthly
            ORDER BY month_date
        """)
        return [BiNewStudentsMonthlyDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_payment_completeness(self) -> list[BiPaymentCompletenessDTO]:
        stmt = text("""
            SELECT payment_state,
                enrollments,
                billed,
                collected,
                pct_of_enrollments
            FROM v_bi_payment_completeness
            ORDER BY enrollments DESC, payment_state
        """)
        return [BiPaymentCompletenessDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_payment_method_mix(self) -> list[BiPaymentMethodMixDTO]:
        stmt = text("""
            SELECT payment_method,
                receipt_count,
                total_collected,
                pct_of_total
            FROM v_bi_payment_method_mix
            ORDER BY total_collected DESC, payment_method
        """)
        return [BiPaymentMethodMixDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_waiting_conversion_stats(self) -> BiWaitingConversionStatsDTO | None:
        stmt = text("""
            SELECT total_conversions,
                avg_days_to_convert,
                min_days,
                max_days,
                median_days
            FROM v_bi_waiting_conversion_stats
        """)
        row = self._session.execute(stmt).first()
        return BiWaitingConversionStatsDTO(**row._mapping) if row else None

    def get_waiting_list_by_month(self) -> list[BiWaitingListByMonthDTO]:
        stmt = text("""
            SELECT joined_month,
                joined_month_date,
                waiting_students
            FROM v_bi_waiting_list_by_month
            ORDER BY joined_month_date
        """)
        return [BiWaitingListByMonthDTO(**r._mapping) for r in self._session.execute(stmt).all()]

    def get_waiting_list_summary(self) -> BiWaitingListSummaryDTO | None:
        stmt = text("""
            SELECT waiting_total,
                waiting_with_enrollment,
                waiting_never_enrolled
            FROM v_bi_waiting_list_summary
        """)
        row = self._session.execute(stmt).first()
        return BiWaitingListSummaryDTO(**row._mapping) if row else None

    def get_weekly_schedule(self) -> list[BiWeeklyScheduleDTO]:
        stmt = text("""
            SELECT day,
                afternoon_groups,
                evening_groups,
                total_groups,
                students_enrolled
            FROM v_bi_weekly_schedule
            ORDER BY CASE day WHEN 'sunday' THEN 0 WHEN 'monday' THEN 1 WHEN 'tuesday' THEN 2 WHEN 'wednesday' THEN 3 WHEN 'thursday' THEN 4 WHEN 'friday' THEN 5 WHEN 'saturday' THEN 6 ELSE 7 END
        """)
        return [BiWeeklyScheduleDTO(**r._mapping) for r in self._session.execute(stmt).all()]
