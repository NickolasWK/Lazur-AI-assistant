# Практика «Benchmark»

## Вариант 1

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();
        for (int i = 0; i < 10000; i++)
            builder.Append('a');
        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        var builderTask = new StringBuilderTask();
        var constructorTask = new StringConstructorTask();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(builderTask, repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(constructorTask, repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 2

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();
        for (int i = 0; i < 10000; i++)
            builder.Append('a');
        string result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        string result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), 10000);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), 10000);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 3

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        string result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        string result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), 10000);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), 10000);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 4

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        if (repetitionCount <= 0)
            throw new ArgumentException();

        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = new Stopwatch();

        stopwatch.Start();

        for (var i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder(10000);

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        string result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        string result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        ITask first = new StringBuilderTask();
        ITask second = new StringConstructorTask();

        double firstDuration = benchmark.MeasureDurationInMs(first, 10000);

        double secondDuration = benchmark.MeasureDurationInMs(second, 10000);

        Assert.Less(secondDuration, firstDuration);
    }
}
```

## Вариант 5

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        string result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        string result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), 10000);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), 10000);

        Assert.Less(builderTime, constructorTime);
    }
}
```

## Вариант 6

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    private void PrepareTask(ITask task)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();
    }

    private double CalculateAverageTime(
        Stopwatch stopwatch,
        int repetitionCount)
    {
        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }

    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        PrepareTask(task);

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return CalculateAverageTime(stopwatch, repetitionCount);
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        var builderTask = new StringBuilderTask();
        var constructorTask = new StringConstructorTask();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(builderTask, repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(constructorTask, repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 7

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = new Stopwatch();

        int completedRuns = 0;

        stopwatch.Start();

        while (completedRuns != repetitionCount)
        {
            task.Run();
            completedRuns += 1;
        }

        stopwatch.Stop();

        double averageTime = stopwatch.Elapsed.TotalMilliseconds / completedRuns;

        return averageTime;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        StringBuilder builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
        {
            builder.Append('a');
        }

        string result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        string result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        Benchmark benchmark = new Benchmark();

        ITask builderTask = new StringBuilderTask();
        ITask constructorTask = new StringConstructorTask();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(builderTask, repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(constructorTask, repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 8

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 9

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = new Stopwatch();
        stopwatch.Start();

        for (int i = 0; i < repetitionCount; i++)
        {
            task.Run();
        }

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
        {
            builder.Append('a');
        }

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        var builderTask = new StringBuilderTask();
        var constructorTask = new StringConstructorTask();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(builderTask, repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(constructorTask, repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 10

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 11

```csharp
using System;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        DateTime start = DateTime.Now;

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        DateTime end = DateTime.Now;

        return (end - start).TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 12

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount - 1; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 13

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```

## Вариант 14

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var stopwatch = Stopwatch.StartNew();

        for (int i = 0; i < repetitionCount; i++)
            task.Run();

        stopwatch.Stop();

        return stopwatch.Elapsed.TotalMilliseconds / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}
```

## Вариант 15

```csharp
using System;
using System.Diagnostics;
using System.Text;
using NUnit.Framework;

public class Benchmark : IBenchmark
{
    public double MeasureDurationInMs(ITask task, int repetitionCount)
    {
        task.Run();

        GC.Collect();
        GC.WaitForPendingFinalizers();

        var timer = Stopwatch.StartNew();

        int counter = 0;

        while (counter < repetitionCount)
        {
            task.Run();
            counter++;
        }

        timer.Stop();

        double totalTime = timer.Elapsed.TotalMilliseconds;

        return totalTime / repetitionCount;
    }
}

public class StringBuilderTask : ITask
{
    public void Run()
    {
        var builder = new StringBuilder();

        for (int i = 0; i < 10000; i++)
            builder.Append('a');

        var result = builder.ToString();
    }
}

public class StringConstructorTask : ITask
{
    public void Run()
    {
        var result = new string('a', 10000);
    }
}

[TestFixture]
public class BenchmarkTests
{
    [Test]
    public void StringConstructorFasterThanStringBuilder()
    {
        var benchmark = new Benchmark();

        int repetitions = 10000;

        double builderTime = benchmark.MeasureDurationInMs(new StringBuilderTask(), repetitions);

        double constructorTime = benchmark.MeasureDurationInMs(new StringConstructorTask(), repetitions);

        Assert.Less(constructorTime, builderTime);
    }
}
```
