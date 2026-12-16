export default function TextArea({ className = '', ...props }) {
  return <textarea className={`form-control form-textarea ${className}`.trim()} {...props} />
}
