from collections import Counter


def vacancy_matches(options, vacancies) -> Counter:
    applicants = list(options)
    seats = [
        (school, seat_number)
        for school in sorted(vacancies)
        for seat_number in range(vacancies[school])
    ]
    seat_owner = {}

    def assign(applicant, seen):
        for school in applicants[applicant]:
            for seat in seats:
                if seat[0] != school or seat in seen:
                    continue
                seen.add(seat)
                if seat not in seat_owner or assign(seat_owner[seat], seen):
                    seat_owner[seat] = applicant
                    return True
        return False

    for applicant in range(len(applicants)):
        assign(applicant, set())

    return Counter(seat[0] for seat in seat_owner)
