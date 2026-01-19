export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center p-8 bg-gradient-to-b from-gray-900 to-gray-800 text-white">
      <div className="text-center max-w-2xl">
        <h1 className="text-5xl font-bold mb-4">BridgeIDE</h1>
        <p className="text-xl text-gray-300 mb-8">
          Cloud-based development environment
        </p>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-12">
          <div className="p-6 bg-gray-700/50 rounded-lg border border-gray-600">
            <h3 className="text-lg font-semibold mb-2">Instant Containers</h3>
            <p className="text-gray-400 text-sm">
              Spin up isolated dev environments in seconds
            </p>
          </div>

          <div className="p-6 bg-gray-700/50 rounded-lg border border-gray-600">
            <h3 className="text-lg font-semibold mb-2">Code Anywhere</h3>
            <p className="text-gray-400 text-sm">
              Access your projects from any browser
            </p>
          </div>

          <div className="p-6 bg-gray-700/50 rounded-lg border border-gray-600">
            <h3 className="text-lg font-semibold mb-2">Collaborative</h3>
            <p className="text-gray-400 text-sm">
              Share and work together in real-time
            </p>
          </div>
        </div>

        <button className="mt-12 px-8 py-3 bg-blue-600 hover:bg-blue-700 rounded-lg font-medium transition-colors">
          Get Started
        </button>
      </div>
    </main>
  );
}
