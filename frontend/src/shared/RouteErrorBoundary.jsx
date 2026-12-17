import { Component } from 'react'

export default class RouteErrorBoundary extends Component {
  state = { hasError: false }

  static getDerivedStateFromError() {
    return { hasError: true }
  }

  componentDidUpdate(previousProps) {
    if (previousProps.resetKey !== this.props.resetKey && this.state.hasError) {
      this.setState({ hasError: false })
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <section className="container page-section" role="alert">
          <h1 className="page-heading">화면을 불러오지 못했어요.</h1>
          <p>잠시 후 새로고침해 다시 시도해 주세요.</p>
          <button type="button" className="btn" onClick={() => window.location.reload()}>
            새로고침
          </button>
        </section>
      )
    }
    return this.props.children
  }
}
