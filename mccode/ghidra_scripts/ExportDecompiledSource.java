// Exports readable decompiler output from the selected program without executing it.
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import java.io.File;
import java.io.FileWriter;
import java.io.PrintWriter;

public class ExportDecompiledSource extends GhidraScript {
    @Override
    public void run() throws Exception {
        if (currentProgram == null) throw new IllegalStateException("No imported program is open.");
        String[] args = getScriptArgs();
        if (args.length < 1) throw new IllegalArgumentException("Provide the output directory as the script argument.");
        File dir = new File(args[0]);
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IllegalStateException("Cannot create decompilation output directory.");
        File output = new File(dir, currentProgram.getName() + ".c");
        DecompInterface decompiler = new DecompInterface();
        decompiler.openProgram(currentProgram);
        int count = 0;
        try (PrintWriter writer = new PrintWriter(new FileWriter(output))) {
            writer.println("/* Decompiled by Ghidra. This is an analysis result, not original source. */");
            writer.println("/* Program: " + currentProgram.getName().replace("*/", "") + " */\n");
            FunctionIterator functions = currentProgram.getFunctionManager().getFunctions(true);
            while (functions.hasNext() && !monitor.isCancelled()) {
                Function function = functions.next();
                DecompileResults result = decompiler.decompileFunction(function, 45, monitor);
                writer.println("\n/* " + function.getName().replace("*/", "") + " at " + function.getEntryPoint() + " */");
                if (result.decompileCompleted() && result.getDecompiledFunction() != null) {
                    writer.println(result.getDecompiledFunction().getC());
                    count++;
                } else {
                    writer.println("/* Decompiler did not produce output: " + result.getErrorMessage().replace("*/", "") + " */");
                }
            }
        } finally {
            decompiler.dispose();
        }
        println("Exported decompiled source for " + count + " functions to " + output.getAbsolutePath());
    }
}
