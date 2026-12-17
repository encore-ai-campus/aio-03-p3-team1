import { useState } from 'react'
import Modal, { ModalHeading } from '../../shared/Modal.jsx'
import ProfileFields from './ProfileFields.jsx'

export default function ProfileDialog({
  profile,
  startingKind,
  onSave,
  onDismiss,
}) {
  const [kind, setKind] = useState(startingKind)
  const [draft, setDraft] = useState(profile)

  function submit(event) {
    event.preventDefault()
    onSave(
      Object.fromEntries(
        Object.entries(draft).map(([key, value]) => [key, value.trim()]),
      ),
    )
  }

  return (
    <Modal id="profileDialog" titleId="profileHeading" onDismiss={onDismiss}>
      <form id="profileForm" onSubmit={submit}>
        <ModalHeading
          id="profileHeading"
          closeLabel="조건 수정 닫기"
          onDismiss={onDismiss}
        >
          나의 조건을 확인해요
        </ModalHeading>
        <div className="dialog-body">
          <div className="profile-tabs" role="group" aria-label="조건 종류">
            <button
              type="button"
              aria-pressed={kind === 'personal'}
              className={kind === 'personal' ? 'active' : ''}
              onClick={() => setKind('personal')}
            >
              개인 조건
            </button>
            <button
              type="button"
              aria-pressed={kind === 'business'}
              className={kind === 'business' ? 'active' : ''}
              onClick={() => setKind('business')}
            >
              사업장 조건
            </button>
          </div>
          <div className="fields-grid profile-dialog-fields" id="profileFields">
            <ProfileFields
              kind={kind}
              values={draft}
              onChange={(field, value) =>
                setDraft((current) => ({ ...current, [field]: value }))
              }
            />
          </div>
          <p className="form-hint">
            모르는 조건은 ‘확인 필요’로 남겨두세요. 월급만으로 소득 구간을
            계산하지 않으며, 실제 소득 인정 기준은 공고별로 확인해야 합니다.
          </p>
        </div>
        <div className="dialog-footer">
          <button
            className="btn outline small"
            type="button"
            onClick={onDismiss}
          >
            닫기
          </button>
          <button className="btn small" type="submit">
            조건 반영하기
          </button>
        </div>
      </form>
    </Modal>
  )
}
