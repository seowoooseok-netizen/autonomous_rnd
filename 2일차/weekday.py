import calendar
import os
import sys
from datetime import datetime

# 요일 헤더(짧은 이름)와 요일 전체 이름 (월=0, 일=6 순서)
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
WEEKDAY_NAMES = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]

# 터미널 ANSI 색상 코드 (토=노란색, 일=빨간색)
YELLOW = "\033[33m"
RED = "\033[31m"
RESET = "\033[0m"  # 색상 초기화

# 요일 인덱스별 색상 (월~금은 None, 토·일만 색상 적용)
WEEKDAY_COLORS = [None, None, None, None, None, YELLOW, RED]


def enable_ansi_colors():
    """Windows 터미널에서 ANSI 색상 출력을 활성화한다."""
    if sys.platform == "win32":
        os.system("")


def colorize(text, color):
    """텍스트에 색상 코드를 적용한다. color가 None이면 그대로 반환."""
    if color:
        return f"{color}{text}{RESET}"
    return text


def format_day(day, weekday_index, highlight_day):
    """날짜 숫자를 정렬해 표시하고, 입력한 날짜는 *로 표시한다."""
    text = f"{day:>2}*" if day == highlight_day else f"{day:>3}"
    return colorize(text, WEEKDAY_COLORS[weekday_index])


def print_month_calendar(year, month, highlight_day):
    """해당 년·월의 달력을 요일 헤더와 함께 출력한다."""
    print(f"\n{'=' * 28}")
    print(f"       {year}년 {month}월 달력")
    print(f"{'=' * 28}")

    # 요일 헤더 출력 (토·일은 색상 적용)
    headers = [colorize(f"{w:>2}", WEEKDAY_COLORS[i]) for i, w in enumerate(WEEKDAYS)]
    print("  ".join(headers))
    print("-" * 28)

    # monthcalendar: 한 달을 주(week) 단위 2차원 리스트로 반환 (0은 빈 칸)
    for week in calendar.monthcalendar(year, month):
        row = []
        for weekday_index, day in enumerate(week):
            if day == 0:
                row.append("   ")  # 이전/다음 달 날짜 자리
            else:
                row.append(format_day(day, weekday_index, highlight_day))
        print("  ".join(row))

    print("-" * 28)
    print("* : 입력한 날짜")


def main():
    enable_ansi_colors()

    try:
        year = int(input("년: "))
        month = int(input("월: "))
        day = int(input("일: "))

        date = datetime(year, month, day)
        weekday_index = date.weekday()  # 월요일=0, 일요일=6
        weekday = colorize(WEEKDAY_NAMES[weekday_index], WEEKDAY_COLORS[weekday_index])

        print_month_calendar(year, month, day)
        print(f"\n{year}년 {month}월 {day}일은 {weekday}입니다.")
    except ValueError:
        print("잘못된 날짜입니다. 올바른 년, 월, 일을 입력해주세요.")


if __name__ == "__main__":
    main()
