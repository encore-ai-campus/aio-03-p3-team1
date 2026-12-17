export function createCalendar(items) {
  const scheduled = items.filter((item) => item.due)
  if (!scheduled.length) return ''
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Benefit Guardian//Service Demo//KO',
    'CALSCALE:GREGORIAN',
  ]
  for (const item of scheduled) {
    const end = new Date(item.due + 'T00:00:00Z')
    end.setUTCDate(end.getUTCDate() + 1)
    lines.push(
      'BEGIN:VEVENT',
      'UID:' + item.id + '-service-demo-20261210@benefit-guardian.example',
      'DTSTAMP:20261210T000000Z',
      'DTSTART;VALUE=DATE:' + item.due.replaceAll('-', ''),
      'DTEND;VALUE=DATE:' + end.toISOString().slice(0, 10).replaceAll('-', ''),
      'SUMMARY:[시연용] ' + item.name + ' 준비 마감',
      'DESCRIPTION:실제 지원사업 일정이 아닌 프로토타입의 예시입니다.',
      'END:VEVENT',
    )
  }
  return [...lines, 'END:VCALENDAR', ''].join('\r\n')
}

export function downloadCalendar(items) {
  const calendar = createCalendar(items)
  if (!calendar) return false
  const url = URL.createObjectURL(
    new Blob([calendar], { type: 'text/calendar;charset=utf-8' }),
  )
  const link = document.createElement('a')
  link.href = url
  link.download = 'benefit_guardian_demo_schedule.ics'
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 2000)
  return true
}
